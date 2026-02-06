# -*- coding: utf-8 -*-
# Author: Yu Zha, Machine Learning Researcher at Jaeger Gruppe
# License: MIT
#
# Copyright (c) 2024 Jaeger Gruppe
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

# Digital Poststelle API - Main application file
# This module provides a FastAPI-based service for processing emails and integrating with Jaeger Cloud

import argparse
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from pathlib import Path
import sys
import os
import json
from datetime import datetime
import requests
from email import policy
from email.parser import BytesParser
import extract_msg
import uuid
import torch
import platform
from config_manager import config
import shutil
from contextlib import asynccontextmanager
import time
from urllib.parse import quote

# Add current directory to system path for module imports
current_script_path = Path(__file__).resolve()
current_dir = current_script_path.parent
sys.path.append(str(current_dir))

from email_classifier import *
from label_transformer import transform_classification_result
from dummy_classifier import generate_dummy_classification_result, is_model_available

# Global variables for application state
config = None
model_loader = None
email_processor = None
jaeger_api = None

def init_globals(env: str):
    """Initialize global variables based on environment
    
    Args:
        env: Environment name ('dev' or 'prod')
    """
    global config, email_processor, jaeger_api
    
    from config_manager import ConfigManager
    config = ConfigManager(env)
    print(f"Environment set to: {env}")
    
    email_processor = EmailProcessor()
    jaeger_api = JaegerCloudAPI()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle manager for FastAPI
    
    Handles initialization and cleanup of resources
    """
    global model_loader
    temp_dir = get_temp_dir()
    print(f"Using temporary directory: {temp_dir}")
    
    print("Starting service and pre-loading models...")
    device = get_device()
    model_path = str(current_dir / config.get('model', 'model_path'))
    choice = config.get('model', 'choice')
    
    model_loader = ModelLoader(model_path, device, choice)
    print("All models loaded, service is ready")
    yield

app = FastAPI(lifespan=lifespan)

@app.post("/refresh-cache/")
async def refresh_cache():
    """Endpoint to refresh all cache data from Jaeger Cloud
    
    Returns:
        JSON response with cache refresh status and timing information
        
    Note: Currently using cached data instead of refreshing from API
    """
    if not jaeger_api:
        raise HTTPException(status_code=500, detail="API not initialized")
    
    try:
        start_time = time.time()
        
        # Always return success from login since we're bypassing it
        jaeger_api.login()
        
        # Skip actual API calls and use cached data
        print("NOTICE: Using cached data instead of refreshing from Jaeger Cloud API")
        
        # Comment out actual API calls
        '''
        all_active_projects = jaeger_api.get_all_projects()
        all_partners = jaeger_api.get_all_partners()
        all_vorgang = jaeger_api.get_all_vorgang()
        all_stichwort = jaeger_api.get_all_stichwort()
        
        jaeger_api.cache_manager.save_projects_cache(all_active_projects)
        jaeger_api.cache_manager.save_partners_cache(all_partners)
        jaeger_api.cache_manager.save_vorgang_cache(all_vorgang)
        jaeger_api.cache_manager.save_stichwort_cache(all_stichwort)
        '''
        
        refresh_time = time.time() - start_time
        
        if email_processor and hasattr(email_processor, 'current_email_data'):
            current_data = email_processor.current_email_data
            if current_data:
                projects, projects_load_time = jaeger_api.cache_manager.load_projects_cache()
                partners, partners_load_time = jaeger_api.cache_manager.load_partners_cache()
                vorgang, vorgang_load_time = jaeger_api.cache_manager.load_vorgang_cache()
                stichwort, stichwort_load_time = jaeger_api.cache_manager.load_stichwort_cache()
                
                email_processor.current_processing_result = {
                    'projects': projects,
                    'partners': partners,
                    'vorgang': vorgang,
                    'stichwort': stichwort,
                    'email_data': current_data
                }
        
        return {
            "status": "success",
            "message": "Using cached data instead of refreshing from API",
            "refresh_time": refresh_time,
            "projects_load_time": projects_load_time if 'projects_load_time' in locals() else 0,
            "partners_load_time": partners_load_time if 'partners_load_time' in locals() else 0,
            "vorgang_load_time": vorgang_load_time if 'vorgang_load_time' in locals() else 0,
            "stichwort_load_time": stichwort_load_time if 'stichwort_load_time' in locals() else 0
        }
        
    except Exception as e:
        print(f"Error refreshing cache: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

def get_temp_dir():
    """Create and return a temporary directory for file processing
    
    Returns:
        Path object pointing to the temporary directory
    """
    app_temp_dir = current_dir / 'tmp'
    
    try:
        app_temp_dir.mkdir(mode=0o777, parents=True, exist_ok=True)
        os.chmod(app_temp_dir, 0o777)
        print(f"Temporary directory created/verified on: {app_temp_dir}")
    except Exception as e:
        print(f"Error creating temporary directory: {str(e)}")
        raise
    
    return app_temp_dir

# CORS configuration for API access
origins = [
    "http://localhost",
    "https://localhost",
    "http://127.0.0.1",
    "https://127.0.0.1",
    "http://172.16.64.140",
    "https://172.16.64.140",
    "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600,
)

class EmailProcessor:
    """Handles email file processing and metadata extraction"""
    def __init__(self):
        self.temp_storage = {}
        
    def parse_msg_file(self, file_path):
        """Parse MSG email file format
        
        Args:
            file_path: Path to the MSG file
            
        Returns:
            Dictionary containing email metadata
        """
        try:
            msg = extract_msg.Message(file_path)

            sender = EmailParser.extract_email_from_string(str(msg.sender))
            recipients = EmailParser.parse_email_addresses(str(msg.to)) if msg.to else []
            cc = EmailParser.parse_email_addresses(str(msg.cc)) if msg.cc else []
            bcc = EmailParser.parse_email_addresses(str(msg.bcc)) if hasattr(msg, 'bcc') and msg.bcc else []
            
            subject = msg.subject if msg.subject else ''
            date = msg.date if msg.date else ''
            
            # Extract Message ID from headers if available
            message_id = None
            if hasattr(msg, 'header') and msg.header:
                for header in msg.header:
                    if header.name.lower() == 'message-id':
                        message_id = header.value
                        break
            
            msg.close()
            
            return {
                'sender': sender,
                'recipients': recipients,
                'cc': cc,
                'bcc': bcc,
                'subject': subject,
                'date': date,
                'message_id': message_id
            }
        except Exception as e:
            print(f"Error parsing MSG file: {str(e)}")
            raise
    
    def parse_eml_file(self, file_path):
        """Parse EML email file format
        
        Args:
            file_path: Path to the EML file
            
        Returns:
            Dictionary containing email metadata
        """
        try:

            with open(file_path, 'rb') as fp:
                msg = BytesParser(policy=policy.default).parse(fp)
                
                sender = EmailParser.extract_email_from_string(msg.get('From', ''))
                recipients = EmailParser.parse_email_addresses(msg.get('To', ''))
                cc = EmailParser.parse_email_addresses(msg.get('Cc', ''))
                bcc = EmailParser.parse_email_addresses(msg.get('Bcc', ''))

                subject = msg.get('Subject', '')
                date = msg.get('Date', '')
                
                # Extract Message ID from headers
                message_id = msg.get('Message-ID', None)
                print(f"Message ID extracted: {message_id}")
                return {
                    'sender': sender,
                    'recipients': recipients,
                    'cc': cc,
                    'bcc': bcc,
                    'subject': subject,
                    'date': date,
                    'message_id': message_id
                }
        except Exception as e:
            print(f"Error parsing EML file: {str(e)}")
            raise

    def cleanup_temp_file(self, file_id):
        """Remove temporary files after processing
        
        Args:
            file_id: ID of the temporary file to clean up
            
        Returns:
            Boolean indicating success or failure
        """
        if file_id in self.temp_storage:
            file_info = self.temp_storage[file_id]
            try:
                if os.path.exists(file_info['path']):
                    os.remove(file_info['path'])
                del self.temp_storage[file_id]
                print(f"Temporary file cleaned: {file_info['path']}")
                return True
            except Exception as e:
                print(f"Error cleaning temporary file: {str(e)}")
                return False
        return False

from cache_manager import CacheManager

class JaegerCloudAPI:
    """Interface for Jaeger Cloud API operations"""
    def __init__(self):
        self.base_url = None
        self.token = None
        self.cache_manager = CacheManager()
        
    def login(self):
        """Authenticate with Jaeger Cloud API
        
        Returns:
            Boolean indicating success or failure
            
        Note: Currently bypassing actual login to use cached data
        """
        self.base_url = config.get('jaeger_cloud', 'base_url')
        print(f"Initializing API with base URL: {self.base_url}")
        print("NOTICE: Login bypassed, using cached data instead of connecting to Jaeger Cloud API")
        
        # Temporarily bypassing actual login to use cached data
        # Original login code commented out below
        '''
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
        
        data = {
            "username": config.get('jaeger_cloud', 'credentials', 'username'),
            "password": config.get('jaeger_cloud', 'credentials', 'password'),
            "itwoRoleId": config.get('jaeger_cloud', 'credentials', 'itwo_role_id')
        }
        
        response = requests.post(
            f"{self.base_url}/logon",
            headers=headers,
            json=data
        )
        
        if response.status_code == 200:
            self.token = response.json()['token']
            return True
        return False
        '''
        
        # Set a dummy token and return success
        self.token = "dummy_token_for_cached_data"
        return True
    
    def get_user_info(self, email):
        """Retrieve user information by email address
        
        Args:
            email: User's email address
            
        Returns:
            List of user information records
        """
        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.token}'
        }
        
        response = requests.get(
            f"{self.base_url}/definitions/2248/elements?$filter=EMAIL eq '{email}'",
            headers=headers
        )
        
        if response.status_code == 200:
            return response.json().get('value', [])
        return []
    
    def get_user_projects(self, username):
        """Retrieve projects associated with a user
        
        Args:
            username: Username to query projects for
            
        Returns:
            List of project records
        """
        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.token}'
        }
        
        all_projects = []
        skip = 0
        page_size = 1000 
        
        while True:
            response = requests.get(
                f"{self.base_url}/definitions/10/elements?$filter=PROJEKTLEITER eq '{username}' and INAKTIV eq false&$skip={skip}&$top={page_size}",
                headers=headers
            )
            
            if response.status_code != 200:
                print(f"Error fetching user projects for {username}, status code: {response.status_code}")
                break
                
            data = response.json()
            current_page_projects = data.get('value', [])
            
            if not current_page_projects:  
                break
                
            all_projects.extend(current_page_projects)
            
            if len(current_page_projects) < page_size: 
                break
                
            skip += page_size
            print(f"Fetched {len(all_projects)} projects for user {username} so far...")
        
        print(f"Total projects fetched for user {username}: {len(all_projects)}")
        return all_projects
    
    def upload_file(self, file_path):
        headers = {
            'Accept': 'text/plain',
            'Authorization': f'Bearer {self.token}'
        }
        
        with open(file_path, 'rb') as f:
            files = {'file': f}
            response = requests.post(
                f"{self.base_url}/definitions/1/files",
                headers=headers,
                files=files
            )
            
        if response.status_code == 200:
            return response.text
        return None
    
    def save_document(self, temp_id, metadata):
        try:
            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': f'Bearer {self.token}'
            }
            
            today = datetime.now().strftime("%Y-%m-%dT00:00:00+01:00")
            recipients = '; '.join(metadata['recipients']) if isinstance(metadata['recipients'], list) else metadata['recipients']

            message_id = metadata.get('message_id', None)
            if message_id:
                if not (message_id.startswith('<') and message_id.endswith('>')):  
                    message_id = f'<{message_id}>'
                print(f"Saving document with Message ID: {message_id}")
            
            data = {
                "files": [
                    {
                        "id": temp_id,
                        "contentType": "application/vnd.ms-outlook"
                    }
                ],
                "values": {
                    "BETREFF": metadata['subject'],
                    "BETRIEBNUMMER": str(metadata.get('BETRIEBNUMMER', '')),
                    "KSTZAEHLER": str(metadata['kstzaehler']),
                    "KSTNUMMER": str(metadata['kstnummer']),
                    "KSTNAME": metadata['kstname'],
                    "DOKTYP": metadata['doktyp'],
                    "VORGANG": metadata.get('vorgang', []),
                    "EINGANGDATUM": today,
                    "FAELLIGDATUMAR": today,
                    "EMAILVON": metadata['sender'],
                    "EMAILAN": recipients,
                    "GPFILTER": metadata.get('GPFILTER', False),
                    "GPNAME1": metadata.get('GPNAME1', ''),
                    "GPNAME1BEZ": metadata.get('GPNAME1', ''),
                    "ADRESSEANZEIGENAME": metadata.get('GPNAME1', ''),
                    "GPNUMMER": str(metadata.get('GPNUMMER', '')),
                    "GPORT": metadata.get('GPORT', ''),
                    "GPPLZ": str(metadata.get('GPPLZ', '')),
                    "GPStrasse": metadata.get('GPStrasse', ''),
                    "GPZAEHLER": str(metadata.get('GPZAEHLER', '')),
                    "INTERNET_MESSAGE_ID": message_id if message_id else ""
                }
            }
            
            response = requests.post(
                f"{self.base_url}/definitions/1/elements",
                headers=headers,
                json=data
            )
            
            print(f"Save document response status code: {response.status_code}")
            
            if response.status_code in [200, 201]:
                try:
                    response_data = response.json()
                    print(f"Document saved successfully, response data: {json.dumps(response_data, indent=2)}")
                    return True
                except json.JSONDecodeError:
                    print("Response is not JSON format, but status code indicates success")
                    return True
            else:
                error_message = ""
                try:
                    error_data = response.json()
                    error_message = json.dumps(error_data)
                    print(f"Error response data: {error_message}")
                except json.JSONDecodeError:
                    error_message = response.text
                    print(f"Error response text: {error_message}")
                
                print(f"Failed to save document, status code: {response.status_code}")
                return False, {"status_code": response.status_code, "error": error_message}
                
        except Exception as e:
            print(f"Error occurred while saving document: {str(e)}")
            import traceback
            print(f"Error stack: {traceback.format_exc()}")
            return False
    
    def get_all_projects(self):
        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.token}'
        }
        
        all_projects = []
        skip = 0
        page_size = 1000
        
        while True:
            response = requests.get(
                f"{self.base_url}/definitions/10/elements?$filter=INAKTIV eq false&$skip={skip}&$top={page_size}",
                headers=headers
            )
            
            if response.status_code != 200:
                print(f"Error fetching projects, status code: {response.status_code}")
                break
                
            data = response.json()
            current_page_projects = data.get('value', [])
            
            if not current_page_projects:
                break
                
            all_projects.extend(current_page_projects)
            
            if len(current_page_projects) < page_size: 
                break
                
            skip += page_size
            print(f"Fetched {len(all_projects)} projects so far...")
        print(self.base_url)
        print(f"Total projects fetched: {len(all_projects)}")
        return all_projects

    def get_all_partners(self):
        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.token}'
        }
        
        all_partners = []
        skip = 0
        page_size = 1000
        
        while True:
            response = requests.get(
                f"{self.base_url}/definitions/356/elements?$skip={skip}&$top={page_size}",
                headers=headers
            )
            
            if response.status_code != 200:
                print(f"Error fetching partners, status code: {response.status_code}")
                break
                
            data = response.json()
            current_page_partners = data.get('value', [])
            
            if not current_page_partners:
                break
                
            all_partners.extend(current_page_partners)
            
            if len(current_page_partners) < page_size: 
                break
                
            skip += page_size
            print(f"Fetched {len(all_partners)} partners so far...")
        
        print(f"Total partners fetched: {len(all_partners)}")
        return all_partners

    def get_all_vorgang(self):
        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.token}'
        }
        
        all_vorgang = []
        skip = 0
        page_size = 1000
        
        while True:
            response = requests.get(
                f"{self.base_url}/definitions/8123/elements?$skip={skip}&$top={page_size}",
                headers=headers
            )
            
            if response.status_code != 200:
                print(f"Error fetching vorgang, status code: {response.status_code}")
                break
                
            data = response.json()
            current_page_vorgang = data.get('value', [])
            
            if not current_page_vorgang:
                break
                
            all_vorgang.extend(current_page_vorgang)
            
            if len(current_page_vorgang) < page_size: 
                break
                
            skip += page_size
            print(f"Fetched {len(all_vorgang)} vorgang entries so far...")
        
        print(f"Total vorgang entries fetched: {len(all_vorgang)}")
        return all_vorgang

    def get_all_stichwort(self):
        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.token}'
        }
        
        all_stichwort = []
        skip = 0
        page_size = 1000
        
        while True:
            response = requests.get(
                f"{self.base_url}/definitions/8125/elements?$skip={skip}&$top={page_size}",
                headers=headers
            )
            
            if response.status_code != 200:
                print(f"Error fetching stichwort, status code: {response.status_code}")
                break
                
            data = response.json()
            current_page_stichwort = data.get('value', [])
            
            if not current_page_stichwort:
                break
                
            all_stichwort.extend(current_page_stichwort)
            
            if len(current_page_stichwort) < page_size: 
                break
                
            skip += page_size
            print(f"Fetched {len(all_stichwort)} stichwort entries so far...")
        
        print(f"Total stichwort entries fetched: {len(all_stichwort)}")
        return all_stichwort

class EmailParser:
    @staticmethod
    def extract_email_from_string(email_str):
        if not email_str:
            return None
            
        try:
            from email.utils import parseaddr
            _, email = parseaddr(email_str)
            
            if email and '@' in email:
                return email.lower()
            
            email_str = email_str.replace('"', '')
            
            if '<' in email_str and '>' in email_str:
                email = email_str.split('<')[1].split('>')[0]
            else:
                email = email_str.strip()
            
            if '@' in email:
                return email.lower()
            return None
            
        except Exception as e:
            print(f"Error extracting email address: {str(e)}, original string: {email_str}")
            return None

    @staticmethod
    def parse_email_addresses(addresses_str):
        if not addresses_str:
            return []
        
        try:
            from email.utils import getaddresses
            addresses_str = addresses_str.replace(';', ',')
            parsed_addresses = getaddresses([addresses_str])
            
            addresses = []
            for _, addr in parsed_addresses:
                if addr and '@' in addr:
                    addresses.append(addr.lower())
            
            if not addresses:
                for addr in addresses_str.split(','):
                    email = EmailParser.extract_email_from_string(addr.strip())
                    if email:
                        addresses.append(email)
            
            return addresses
        except Exception as e:
            print(f"Error parsing email addresses: {str(e)}, original string: {addresses_str}")
            addresses = []
            for addr in addresses_str.replace(';', ',').split(','):
                email = EmailParser.extract_email_from_string(addr.strip())
                if email:
                    addresses.append(email)
            return addresses

    EMAIL_HEADERS_MAPPING = {
        'from': ['From', 'Von', 'Absender', 'De', 'Da', 'От', 'От кого', 'Från', 'Fra', 'Van', 'Mittente', 'Od'],
        'to': ['To', 'An', 'Empfänger', 'A', 'Para', 'Кому', 'Till', 'Til', 'Aan', 'Destinatario', 'Do', 'Para'],
        'cc': ['Cc', 'Kopie', 'Kopie an', 'Copia', 'Копия', 'Kopia', 'Kopi', 'Cc', 'Copia', 'Kopia'],
        'bcc': ['Bcc', 'Blindkopie', 'Bcc', 'Copia oculta', 'Скрытая копия', 'Hemlig kopia', 'Blind kopi', 'Bcc', 'Copia nascosta', 'Ukryta kopia']
    }
    
    @staticmethod
    def get_header_value(msg, header_type):
        for header in EmailParser.EMAIL_HEADERS_MAPPING.get(header_type, []):
            value = msg.get(header, '')
            if value:
                return value
        return ''
    
    @staticmethod
    def parse_email_file(file_path):
        try:
            email_addresses = set()
            file_path_obj = Path(file_path) if not isinstance(file_path, Path) else file_path
            file_suffix = file_path_obj.suffix.lower()
            
            if file_suffix == '.msg':
                try:
                    msg = extract_msg.Message(file_path)
                    
                    if msg.sender:
                        sender_email = EmailParser.extract_email_from_string(str(msg.sender))
                        if sender_email:
                            email_addresses.add(sender_email)

                    if msg.to:
                        for email in EmailParser.parse_email_addresses(str(msg.to)):
                            email_addresses.add(email)

                    if msg.cc:
                        for email in EmailParser.parse_email_addresses(str(msg.cc)):
                            email_addresses.add(email)

                    if hasattr(msg, 'bcc') and msg.bcc:
                        for email in EmailParser.parse_email_addresses(str(msg.bcc)):
                            email_addresses.add(email)

                    metadata = {
                        'subject': msg.subject or '',
                        'to': ', '.join(EmailParser.parse_email_addresses(str(msg.to))),
                        'cc': ', '.join(EmailParser.parse_email_addresses(str(msg.cc))),
                        'bcc': ', '.join(EmailParser.parse_email_addresses(str(msg.bcc))) if hasattr(msg, 'bcc') and msg.bcc else '',
                        'date': str(msg.date) if msg.date else '',
                        'from': EmailParser.extract_email_from_string(str(msg.sender)) or ''
                    }

                    msg.close()
                    
                except Exception as e:
                    print(f"Error parsing MSG file: {str(e)}")
                    raise
                
            elif file_suffix == '.eml':
                try:
                    with open(file_path, 'rb') as fp:
                        msg = BytesParser(policy=policy.default).parse(fp)

                        for header_type, headers in EmailParser.EMAIL_HEADERS_MAPPING.items():
                            for header in headers:
                                header_value = msg.get(header, '')
                                if header_value:
                                    for email in EmailParser.parse_email_addresses(header_value):
                                        email_addresses.add(email)
                        
                        metadata = {
                            'subject': msg.get('Subject', ''),
                            'to': ', '.join(EmailParser.parse_email_addresses(EmailParser.get_header_value(msg, 'to'))),
                            'cc': ', '.join(EmailParser.parse_email_addresses(EmailParser.get_header_value(msg, 'cc'))),
                            'bcc': ', '.join(EmailParser.parse_email_addresses(EmailParser.get_header_value(msg, 'bcc'))),
                            'date': msg.get('Date', ''),
                            'from': EmailParser.extract_email_from_string(EmailParser.get_header_value(msg, 'from')) or ''
                        }
                except Exception as e:
                    print(f"Error parsing EML file: {str(e)}")
                    raise
            else:
                raise ValueError(f"Unsupported email file format: {file_suffix}")
            
            email_list = sorted(list(email_addresses))
            print(f"Parsed email addresses: {email_list}")
            print(f"Parsed metadata: {metadata}")
            
            return email_list, metadata
            
        except Exception as e:
            print(f"Error parsing email: {str(e)}")
            raise

def get_device():
    runtime_env = os.getenv('RUNTIME_ENV', 'cpu')
    
    if runtime_env == 'cpu':
        return torch.device('cpu')
    
    if runtime_env == 'gpu':
        if torch.cuda.is_available():
            return torch.device('cuda')
        else:
            print("GPU requested but CUDA not available, falling back to CPU")
            return torch.device('cpu')
    
    if runtime_env == 'mps':
        if platform.system() == 'Darwin' and torch.backends.mps.is_available():
            return torch.device('mps')
        else:
            print("MPS requested but not available, falling back to CPU")
            return torch.device('cpu')
    
    return torch.device('cpu')

@app.post("/process-email/")
async def upload_email(file: UploadFile = File(...)):
    if not jaeger_api:
        raise HTTPException(status_code=500, detail="API not initialized")
    if not file.filename.endswith(('.msg', '.eml')):
        raise HTTPException(status_code=400, detail="Invalid file type")
        
    try:
        progress_steps = {
            "saving_file": 10,
            "parsing_email": 30,
            "login_jaeger": 50,
            "fetching_info": 70,
            "processing_ml": 90,
            "complete": 100
        }
        
        temp_dir_id = str(uuid.uuid4())
        temp_base_dir = get_temp_dir()
        temp_dir = temp_base_dir / temp_dir_id
        temp_dir.mkdir(mode=0o777, exist_ok=True)
        os.chmod(temp_dir, 0o777)
        
        temp_path = temp_dir / file.filename

        file_size = 0
        chunk_size = 1024 * 1024 
        with open(temp_path, 'wb') as f:
            while chunk := await file.read(chunk_size):
                file_size += len(chunk)
                f.write(chunk)
                current_progress = min(10, int((file_size / (file_size + 1)) * 10))
                print(f"Upload progress: {current_progress}%")

        os.chmod(temp_path, 0o666)
        print(f"Progress: {progress_steps['saving_file']}% - File saved")

        if file.filename.endswith('.msg'):
            metadata = email_processor.parse_msg_file(temp_path)
        else:
            metadata = email_processor.parse_eml_file(temp_path)
        print(f"Progress: {progress_steps['parsing_email']}% - Email parsed")

        if not jaeger_api.login():
            raise HTTPException(status_code=500, detail="Failed to login to Jaeger Cloud")
        print(f"Progress: {progress_steps['login_jaeger']}% - Logged in to Jaeger")
        
        # Check if email has already been uploaded using Message ID
        if 'message_id' in metadata and metadata['message_id']:
            message_id = metadata['message_id']
            # Clean up the message_id if it has < > brackets
            if message_id.startswith('<') and message_id.endswith('>'):
                message_id = message_id
            else:
                message_id = f'<{message_id}>'

            headers = {
                'Accept': 'application/json',
                'Authorization': f'Bearer {jaeger_api.token}'
            }
            
            # URL encode the message_id to handle special characters
            encoded_message_id = quote(message_id)
            url = f"{jaeger_api.base_url}/definitions/1/elements?$filter=INTERNET_MESSAGE_ID eq {encoded_message_id}"
            
            response = requests.get(url, headers=headers)
            
            if response.status_code == 200:
                result = response.json()
                # If value array is not empty, the email already exists
                if result.get('value') and len(result['value']) > 0:
                    return {
                        "status": "already_exists",
                        "message": "Diese E-Mail wurde bereits hochgeladen.",
                        "message_id": message_id,
                        "type": "duplicate_email"
                    }

        all_projects = {'alle': []}
        
        cloud_info_start_time = time.time()
        cache_used = True
        all_active_projects, projects_load_time = jaeger_api.cache_manager.load_projects_cache()
        print(f"Projects cache load time: {projects_load_time:.4f} seconds")
        all_partners_unfiltered, partners_load_time = jaeger_api.cache_manager.load_partners_cache()
        print(f"Partners cache load time: {partners_load_time:.4f} seconds")
        
        if all_active_projects is None:
            cache_used = False
            all_active_projects = jaeger_api.get_all_projects()
            jaeger_api.cache_manager.save_projects_cache(all_active_projects)
            
        if all_partners_unfiltered is None:
            cache_used = False
            all_partners_unfiltered = jaeger_api.get_all_partners()
            jaeger_api.cache_manager.save_partners_cache(all_partners_unfiltered)

        vorgang_data, vorgang_load_time = jaeger_api.cache_manager.load_vorgang_cache()
        print(f"vorgang cache load time: {vorgang_load_time:.4f} seconds")
        stichwort_data, stichwort_load_time = jaeger_api.cache_manager.load_stichwort_cache()
        print(f"Stichwort cache load time: {stichwort_load_time:.4f} seconds")

        if vorgang_data is None:
            cache_used = False
            vorgang_data = jaeger_api.get_all_vorgang()
            jaeger_api.cache_manager.save_vorgang_cache(vorgang_data)

        if stichwort_data is None:
            cache_used = False
            stichwort_data = jaeger_api.get_all_stichwort()
            jaeger_api.cache_manager.save_stichwort_cache(stichwort_data)
        
        user_betrieb_nummer = None
        for email in [metadata['sender']] + metadata['recipients'] + metadata['cc'] + metadata.get('bcc', []):
            user_info = jaeger_api.get_user_info(email)
            for user in user_info:
                betrieb_nummer = user['values'].get('BETRIEBNUMMER')
                if betrieb_nummer:
                    user_betrieb_nummer = betrieb_nummer
                    break
            if user_betrieb_nummer:
                break

        all_partners = [
            p for p in all_partners_unfiltered
            if str(p['values'].get('BETRIEBNUMMER')) == str(user_betrieb_nummer)
        ] if user_betrieb_nummer else []
        all_email_addresses = [metadata['sender']] + metadata['recipients'] + metadata['cc'] + metadata.get('bcc', [])
        all_usernames = []
        all_user_projects = {}
        
        for email in all_email_addresses:
            user_info = jaeger_api.get_user_info(email)
            for user in user_info:
                username = user['values'].get('NUTZERNAME')
                betrieb_nummer = user['values'].get('BETRIEBNUMMER')
                user_name = user['values'].get('NAMEVOLL')
                
                if username and betrieb_nummer:
                    all_usernames.append(username)
                    
                    projects = jaeger_api.get_user_projects(username)
                    if projects:
                        filtered_user_projects = [
                            p for p in projects
                            if str(p['values'].get('BETRIEBNUMMER')) == str(betrieb_nummer)
                        ]
                        project_key = user_name if user_name else email
                        all_user_projects[project_key] = [
                            {
                                'name': p['values'].get('KSTANZEIGENAME'),
                                'KSTNUMMER': p['values'].get('KSTNUMMER'),
                                'KSTZAEHLER': p['values'].get('KSTZAEHLER'),
                                'display_name': p['values'].get('KSTNAME')
                            }
                            for p in filtered_user_projects
                        ]
                        projects_found = True
            
            user_info = jaeger_api.get_user_info(email)
            for user in user_info:
                username = user['values'].get('NUTZERNAME')
                betrieb_nummer = user['values'].get('BETRIEBNUMMER')
                user_name = user['values'].get('NAMEVOLL')
                
                if all_active_projects and betrieb_nummer:
                    filtered_projects = [
                        p for p in all_active_projects 
                        if str(p['values'].get('BETRIEBNUMMER')) == str(betrieb_nummer)
                    ]
                    project_list = [
                        {
                            'name': p['values'].get('KSTANZEIGENAME'),
                            'KSTNUMMER': p['values'].get('KSTNUMMER'),
                            'KSTZAEHLER': p['values'].get('KSTZAEHLER'),
                            'display_name': p['values'].get('KSTNAME')
                        }
                        for p in filtered_projects
                    ]
                    if 'alle' not in all_projects:
                        all_projects['alle'] = project_list
                    else:
                        all_projects['alle'].extend(project_list)
                
                if username and betrieb_nummer:
                    projects = jaeger_api.get_user_projects(username)
                    if projects:
                        filtered_user_projects = [
                            p for p in projects
                            if str(p['values'].get('BETRIEBNUMMER')) == str(betrieb_nummer)
                        ]
                        project_key = user_name if user_name else email
                        all_projects[project_key] = [
                            {
                                'name': p['values'].get('KSTANZEIGENAME'),
                                'KSTNUMMER': p['values'].get('KSTNUMMER'),
                                'KSTZAEHLER': p['values'].get('KSTZAEHLER'),
                                'display_name': p['values'].get('KSTNAME')
                            }
                            for p in filtered_user_projects
                        ]
                        projects_found = True
            
        for key, projects in all_user_projects.items():
            all_projects[key] = projects

        for key in all_projects:
            if key in all_projects:
                unique_projects = {
                    (p['KSTNUMMER'], p['KSTZAEHLER']): p 
                    for p in all_projects[key]
                }.values()
                all_projects[key] = list(unique_projects)
        cloud_info_end_time = time.time()
        cloud_info_time = cloud_info_end_time - cloud_info_start_time

        use_dummy_classifier = config.get('model', 'use_dummy_classifier')
        model_available = is_model_available()
        
        if use_dummy_classifier or not model_available:
            if use_dummy_classifier:
                print("Using dummy classifier as configured in settings")
            else:
                print("Model hardware not available (CUDA/MPS), falling back to dummy classifier")
                
            email_text = f"Email from {metadata['sender']} to {', '.join(metadata['recipients'])} with subject: {metadata['subject']}"
            classification_result = generate_dummy_classification_result(email_text, metadata)
        else:
            classification_result = email2text(
                Path(temp_path),
                model_loader,
                min_attachment_size=config.get('file_processing', 'min_attachment_size'),
                text_length=config.get('file_processing', 'text_length')
            )
        
        classification_result = transform_classification_result(classification_result)
        
        email_processor.temp_storage[temp_dir_id] = {
            'path': temp_path,
            'metadata': metadata,
            'original_filename': file.filename
        }
        
        print(f"Progress: {progress_steps['complete']}% - Processing complete")
        
        return {
            'type': 'new_email',
            'status': 'success',
            'data': {
                'file_id': temp_dir_id,
                'metadata': metadata,
                'projects': all_projects,
                'partners': [
                    {
                        'betriebnummer': p['values'].get('BETRIEBNUMMER'),
                        'kstnummer': p['values'].get('KSTNUMMER'),
                        'gpname1': p['values'].get('GPNAME1'),
                        'gpnummer': p['values'].get('GPNUMMER'),
                        'gport': p['values'].get('GPORT'),
                        'gpplz': p['values'].get('GPPLZ'),
                        'gpstrasse': p['values'].get('GPStrasse'),
                        'gpzaehler': p['values'].get('GPZAEHLER'),
                        'gpfilter': True
                    }
                    for p in all_partners
                ],
                'classification': classification_result,
                'cloud_info_time': cloud_info_time,
                'cache_used': cache_used,
                'vorgang': [
                    {
                        'Vorgang': item['values'].get('Vorgang'),
                        'PROJEKT_Zaehler': item['values'].get('PROJEKT_Zaehler')
                    }
                    for item in (vorgang_data or [])
                ],
                'stichwort': [
                    {
                        'Stichwort': item['values'].get('Stichwort'),
                        'PROJEKT_Zaehler': item['values'].get('PROJEKT_Zaehler')
                    }
                    for item in (stichwort_data or [])
                ]
            }
        }
        
    except Exception as e:
        if 'temp_dir' in locals() and temp_dir.exists():
            shutil.rmtree(temp_dir)
        print(f"Error in upload_email: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/save-document/")
async def save_document(data: dict):
    try:
        print("Received data content:")
        print(json.dumps(data, indent=2, ensure_ascii=False))
        
        try:
            kstnummer = int(data['kstnummer'])
        except (ValueError, TypeError):
            kstnummer = data['kstnummer']
            
        try:
            kstzaehler = int(data['kstzaehler'])
        except (ValueError, TypeError):
            kstzaehler = data['kstzaehler']
            
        file_info = email_processor.temp_storage.get(data['file_id'])
        if not file_info:
            raise HTTPException(status_code=404, detail="File not found")
            
        temp_id = jaeger_api.upload_file(file_info['path'])
        if not temp_id:
            raise HTTPException(status_code=500, detail="Failed to upload file")
            
        today = datetime.now().strftime("%Y-%m-%dT00:00:00+01:00")
            
        document_metadata = {
            'subject': file_info['metadata']['subject'],
            'kstzaehler': kstzaehler,  
            'kstnummer': kstnummer,    
            'kstname': data['kstname'],
            'doktyp': data['doktyp'],
            'vorgang': data.get('vorgang', []),
            'BETRIEBNUMMER': data.get('BETRIEBNUMMER', ''),
            'EINGANGDATUM': today,
            'FAELLIGDATUMAR': today,
            'sender': file_info['metadata']['sender'],
            'recipients': file_info['metadata']['recipients'],
            'GPFILTER': data.get('GPFILTER', False),
            'GPNAME1': data.get('GPNAME1', ''),
            'GPNAME1BEZ': data.get('GPNAME1', ''),
            'ADRESSEANZEIGENAME': data.get('GPNAME1', ''),
            'GPNUMMER': data.get('GPNUMMER', ''),
            'GPORT': data.get('GPORT', ''),
            'GPPLZ': data.get('GPPLZ', ''),
            'GPStrasse': data.get('GPStrasse', ''),
            'GPZAEHLER': data.get('GPZAEHLER', ''),
            'PersonAnzeige': data.get('PersonAnzeige', ''),
            'message_id': file_info['metadata'].get('message_id', None)
        }
        
        result = jaeger_api.save_document(temp_id, document_metadata)

        if isinstance(result, tuple):
            success, error_info = result
        else:
            success = result
            error_info = None
        
        if success:
            try:
                temp_file_path = Path(file_info['path'])
                temp_dir = temp_file_path.parent
                
                if temp_dir.exists():
                    shutil.rmtree(temp_dir)
                    print(f"Temporary directory and its contents removed: {temp_dir}")

                if data['file_id'] in email_processor.temp_storage:
                    del email_processor.temp_storage[data['file_id']]
                    print(f"Temporary storage entry removed for file_id: {data['file_id']}")
            except Exception as e:
                print(f"Warning: Error while cleaning temporary files: {str(e)}")
        
        if not success and error_info:
            return {"success": success, "error": error_info}
        else:
            return {"success": success}
        
    except Exception as e:
        try:
            if 'file_info' in locals() and file_info:
                temp_file_path = Path(file_info['path'])
                temp_dir = temp_file_path.parent

                if temp_dir.exists():
                    shutil.rmtree(temp_dir)
                if data['file_id'] in email_processor.temp_storage:
                    del email_processor.temp_storage[data['file_id']]
        except Exception as cleanup_error:
            print(f"Error during cleanup after exception: {str(cleanup_error)}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--env', choices=['dev', 'prod'], required=True, 
                       help='Specify environment: dev or prod')
    args = parser.parse_args()

    init_globals(args.env)
    
    if args.env == 'dev':
        home_directory = Path.home()
        certs_directory = home_directory / '.office-addin-dev-certs'
        cert_file = certs_directory / 'localhost.crt'
        key_file = certs_directory / 'localhost.key'
        uvicorn.run(app, host='0.0.0.0', port=8000, 
                    ssl_keyfile=key_file, ssl_certfile=cert_file)
    else:
        cert_file = '/etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de/fullchain.pem'
        key_file = '/etc/letsencrypt/live/digitalepoststelle.jaeger-gruppe.de/privkey.pem'
        uvicorn.run(app, host='0.0.0.0', port=8000,
                    ssl_keyfile=key_file, ssl_certfile=cert_file)
