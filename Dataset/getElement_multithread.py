# -*- coding: utf-8 -*-
# Author: Yu Zha, Machine Learning Researcher at Jaeger Gruppe
# License: MIT
#
# Copyright (c) 2023 Jaeger Gruppe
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
# 
import json
import re
import csv
from io import BytesIO
import multiprocessing
from email import message_from_string
from email.header import decode_header
from extract_msg import Message
import pandas as pd
from tqdm import tqdm
import configparser
import concurrent.futures
from requests import Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import time
import logging
from pathlib import Path

csv.field_size_limit(1000000000)

config = configparser.ConfigParser()
config.read('./Dataset/config_Elements.ini')

TESTSYS = False 
SAVE_MSG = True

base_url = config.get('Test_API' if TESTSYS else 'API', 'base_url')
definitionId = config.get('Param', 'definitionId')
filter = config.get('Param', 'filter')
loadFileInfo = config.get('Param', 'loadFileInfo')
batch_size = int(config.get('Param', 'batch_size'))
key_column_name = config.get('Param', 'key_column_name')
max_retries = int(config.get('Param', 'max_retries'))
min_attachment_size = int(config.get('Param', 'min_attachment_size'))

username = config.get('Test_Tokens' if TESTSYS else 'Tokens', 'username')
password = config.get('Test_Tokens' if TESTSYS else 'Tokens', 'password')
itwo_role_id = config.get('Test_Tokens' if TESTSYS else 'Tokens', 'itwo_role_id')


main_folder_str = config.get('Test_Path' if TESTSYS else 'Path', 'main_folder')
main_folder = Path(main_folder_str)
filename = config.get('Test_Path' if TESTSYS else 'Path', 'filename')
attachment_foldername = config.get('Test_Path' if TESTSYS else 'Path', 'attachment_foldername')


def get_session(retries=10, backoff_factor=1, status_forcelist=(500, 502, 504), session=None):
    session = session or Session()
    retry = Retry(
        total=retries,
        read=retries,
        connect=retries,
        backoff_factor=backoff_factor,
        status_forcelist=status_forcelist
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    return session


def getToken():
    session = get_session()
    timeout_duration = 10 
    payload = json.dumps({
        "username": username,
        "password": password,
        "itwoRoleId": itwo_role_id
    })
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }
    token_url = f'{base_url}/logon'
    response = session.post(token_url, headers=headers, data=payload, timeout=timeout_duration)
    return response.json()['token']

def getTotalNum(token):
    session = get_session()
    timeout_duration = 10 
    payload = {}
    headers = {
        'Accept': 'text/plain',
        'Authorization': f'Bearer {token}'
    }
    url = f"{base_url}/definitions/{definitionId}/elements/$count{'?$filter=' + filter if filter else ''}"
    response = session.get(url, headers=headers, data=payload, timeout=timeout_duration)
    #response = requests.request("GET", url, headers=headers, data=payload)
    return int(response.text)


def getFiles(token, file_info, item):
    file_id = file_info['id'] if 'id' in file_info else file_info
    file_name = file_info['name'] if 'name' in file_info else None
    revision_Id = item[key_column_name]

    session = get_session()
    timeout_duration = 60 if SAVE_MSG else 10

    headers = {
        'Accept': 'text/plain',
        'Authorization': f'Bearer {token}'
    }

    url = f"{base_url}/definitions/{definitionId}/files/{file_id}"

    retries = 0

    while retries < max_retries:
        try:
            response = session.get(url, headers=headers, timeout=timeout_duration)

            if response.status_code == 200:
                decoded_msg_dict = {}

                if not file_info['name'].endswith('.msg'):
                    save_path = Path(main_folder) / 'non msg' / 'files' / revision_Id / (file_name or 'unknown')
                    save_path.parent.mkdir(parents=True, exist_ok=True)

                    with open(save_path, 'wb') as f:
                        f.write(response.content)
                    return decoded_msg_dict

                if SAVE_MSG:
                    save_path = Path(main_folder) / 'msg' / 'files' / revision_Id / (file_name or 'unknown')
                    save_path.parent.mkdir(parents=True, exist_ok=True)

                    with open(save_path, 'wb') as f:
                        f.write(response.content)

                
                msg = Message(BytesIO(response.content))

                decoded_msg_dict, message_id = parse_email_header(str(msg.header))
                decoded_msg_dict['Body'] = msg.body

                if msg.attachments:
                    for attachment in msg.attachments:
                        if str(attachment.type) == 'AttachmentType.DATA':
                            attachment_size = len(attachment.data) if hasattr(attachment, 'data') and attachment.data is not None else 0

                            if attachment_size < min_attachment_size:
                                continue
                            attachment_folder_path = Path(main_folder) / attachment_foldername / message_id
                            attachment_folder_path.mkdir(parents=True, exist_ok=True)

                            save_path = attachment_folder_path / attachment.longFilename

                            with open(save_path, 'wb') as f:
                                f.write(attachment.data)
                return decoded_msg_dict

            else:
                print(f"Request failed with status code: {response.status_code}")
                print(f"Response body: {response.text}")
                return None

        except Exception as e:
            print(f"Request error: {e}")
            if retries < max_retries:
                print(f"fetching failed for file: {file_id} attempting to retry... {retries} time")
                new_token = getToken()
                if new_token is not None:
                    headers['Authorization'] = f'Bearer {new_token}'
                    retries += 1
                    time.sleep(2 ** retries)
                    continue
                else:
                    print(f"token retrieval failed for file: {file_id}. Exiting loop.")
                    break
            else:
                print(f"Exceeded maximum retries for file: {file_id}")
                break

    return None


def flatten_dict(d, parent_key='', sep='_'):
    items = {}
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.update(flatten_dict(v, new_key, sep=sep))
        elif isinstance(v, list):
            for idx, elem in enumerate(v):
                if isinstance(elem, dict):
                    items.update(flatten_dict(elem, f"{new_key}{sep}{idx}", sep=sep))
                else:
                    items[f"{new_key}{sep}{idx}"] = elem if not isinstance(elem, str) else elem.replace('\x00', '')
        else:
            items[new_key] = v if not isinstance(v, str) else v.replace('\x00', '')
    return items

def save_to_csv(header_data_dict, item, csv_file_path):
    # 假设 'unique_key' 是确定唯一性的字段
    unique_key = key_column_name

    # Flatten the input dicts and remove NUL characters
    item = flatten_dict(item)
    header_data_dict = flatten_dict(header_data_dict)

    # Merging item and header_data_dict into a single row
    merged_data = {**header_data_dict, **item}

    # Clean up data by replacing tabs with spaces
    for key, value in merged_data.items():
        if isinstance(value, str):
            merged_data[key] = value.replace('\t', ' ').replace('\'', ' ')
    all_headers = list(merged_data.keys())

    old_data = []
    existing_headers = []
    existing_keys = set()  # 用于存储现有数据的唯一键值集合

    if csv_file_path.exists():
        # Read the existing data and headers from the CSV file
        with open(csv_file_path, 'r', newline='', encoding='utf-8') as csv_file:
            reader = csv.DictReader(csv_file, delimiter='\t', quotechar='\'', quoting=csv.QUOTE_ALL)
            existing_headers = reader.fieldnames
            old_data = [row for row in reader]
            existing_keys = set(row[unique_key] for row in old_data if unique_key in row)

    # 检查新数据是否已经存在
    if unique_key in merged_data and merged_data[unique_key] in existing_keys:
        # 如果数据已存在，跳过写入
        return

    # Check if new headers are a subset of existing headers
    if set(all_headers).issubset(set(existing_headers)):
        # If new headers are a subset, append the new row
        with open(csv_file_path, 'a', newline='', encoding='utf-8') as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=existing_headers, delimiter='\t', quotechar='\'', quoting=csv.QUOTE_ALL)
            writer.writerow(merged_data)
    else:
        # Combine existing headers with new headers
        combined_headers = list(dict.fromkeys(existing_headers + all_headers))

        # Rewrite the file with combined headers and updated data
        new_data = [merged_data] + old_data
        with open(csv_file_path, 'w', newline='', encoding='utf-8') as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=combined_headers, delimiter='\t', quotechar='\'', quoting=csv.QUOTE_ALL)
            writer.writeheader()
            for data_row in new_data:
                writer.writerow(data_row)




def parse_email_header(msg_header):
    """
    Parses an email header and returns the decoded message dictionary and message ID.

    Args:
    - msg_header (str): The raw message header.

    Returns:
    - tuple: A tuple containing the decoded message dictionary and the message ID.
    """
    email_message = message_from_string(msg_header)

    decoded_msg_dict = {}
    message_id = ''
    for header_name, header_value in email_message.items():
        decoded_parts = decode_header(header_value)

        decoded_string = ''
        for part, encoding in decoded_parts:
            if isinstance(part, bytes):
                if encoding:
                    decoded_string += part.decode(encoding, errors='replace')
                else:
                    decoded_string += part.decode('iso-8859-1', errors='replace')
            else:
                decoded_string += part

        if header_name.lower() == 'message-id':
            if len(decoded_string) != 0:
                match = re.search(r'<[^>]+>', decoded_string)
                if match is not None:
                    message_id = match.group(0)
                else:
                    message_id = f'message_id_{decoded_string}'
            else:
                message_id = 'empty'
        decoded_msg_dict[header_name] = decoded_string.strip()

    return decoded_msg_dict, message_id


def read_revision_ids_from_csv(file_path, columns_to_read):
    if file_path.is_file():
        df = pd.read_csv(file_path, delimiter='\t', quotechar='\'', quoting=csv.QUOTE_ALL, usecols=columns_to_read, encoding='utf-8', dtype=str)
        if key_column_name in df.columns:
            return df[key_column_name].tolist()
    return []


def data_fetching_thread(token, skip_start, batch_size_per_thread, thread_idx, total_for_thread):
    progress_bar = tqdm(total=total_for_thread, position=thread_idx, desc=f"Thread {thread_idx}", leave=True)
    temp_csv_filename = f"temp_csv_{thread_idx}.csv"

    columns_to_read = [key_column_name]
    save_path = Path(main_folder) / 'non msg'
    msg_revisionId_list = read_revision_ids_from_csv(Path(main_folder) / 'msg' / 'processed' / temp_csv_filename, columns_to_read)
    non_msg_revisionId_list = read_revision_ids_from_csv(Path(main_folder) / 'non msg' / 'processed' / temp_csv_filename, columns_to_read)

    skip_end = skip_start + batch_size_per_thread
    skip_start = skip_start + len(msg_revisionId_list) + len(non_msg_revisionId_list)
    progress_bar.update(len(msg_revisionId_list) + len(non_msg_revisionId_list))
    session = get_session()
    payload = {}
    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {token}'
    }

    retries = 0

    while skip_start < skip_end:
        processed_items_count = 0

        try:
            current_url = f"{base_url}/definitions/{definitionId}/elements?{'loadFileInfo=true' if loadFileInfo else ''}{'&$filter=' + filter if filter else ''}{'&$top=' + str(batch_size) if batch_size else ''}{'&$skip=' + str(skip_start) if batch_size else ''}"
            response = session.get(current_url, headers=headers, data=payload)
            
            json_data = response.json()['value']
            items_processed_in_batch = 0
            for item in json_data:
                if item[key_column_name] in msg_revisionId_list or item[key_column_name] in non_msg_revisionId_list:
                    items_processed_in_batch += 1
                    progress_bar.update(1)
                    continue
                words = ['Adressen', 'Kostenstellen', 'Personalliste']
                path_parts = main_folder.parts

                if all(word not in path_part for word in words for path_part in path_parts):

                    if 'files' in item and item['files']:
                        for file_info in item['files']:
                            if len(file_info) > 0:
                                decoded_msg_dict = getFiles(token, file_info, item)

                            if decoded_msg_dict is None:
                                logging.error(f"Failed to process file: {file_info['id']} or {file_info.get('name', 'Unknown')}")
                                continue  

                            if not file_info['name'].endswith('.msg'):
                                save_path = Path(main_folder) / 'non msg'
                                save_path.mkdir(parents=True, exist_ok=True)
                                save_to_csv(decoded_msg_dict, item, Path(save_path) / temp_csv_filename)
                            else:
                                processed_save_path = Path(main_folder) / 'msg' / 'combined_data'
                                processed_save_path.mkdir(parents=True, exist_ok=True)
                                save_to_csv(decoded_msg_dict, item, Path(processed_save_path) / temp_csv_filename)

                                if SAVE_MSG:
                                    saved_save_path = Path(main_folder) / 'msg' / 'initial_data'
                                    saved_save_path.mkdir(parents=True, exist_ok=True)
                                    empty_dict = {}
                                    save_to_csv(empty_dict, item, Path(saved_save_path) / temp_csv_filename)
                else:
                    decoded_msg_dict = {} 
                    save_path = Path(main_folder) / 'non msg'
                    save_path.mkdir(parents=True, exist_ok=True)
                    save_to_csv(decoded_msg_dict, item, Path(save_path) / temp_csv_filename)


                items_processed_in_batch += 1
                progress_bar.update(1)

            processed_items_count += items_processed_in_batch
            skip_start += items_processed_in_batch
            
            retries = 0
        except Exception as e:
            print(f"data_fetching_thread Request error: {e}")
            if retries < max_retries:
                print(f"Thread {thread_idx} attempting to retry...{retries} time")
                new_token = getToken()
                if new_token is not None:
                    headers['Authorization'] = f'Bearer {new_token}'
                    retries += 1

                    # 更新skip_start以跳过已处理的项目
                    skip_start += processed_items_count
                    processed_items_count = 0  # 重置已处理项目计数
                    time.sleep(2 ** retries)  # 指数退避策略

                    # 重试前重置items_processed_in_batch
                    items_processed_in_batch = 0
                    continue
                else:
                    print(f"Thread {thread_idx} token retrieval failed. Exiting loop.")
                    break
            else:
                print(f"Thread {thread_idx} exceeded maximum retry attempts.")
                break

    progress_bar.n = skip_start
    progress_bar.refresh()
    progress_bar.close()


def main():
    main_folder.mkdir(parents=True, exist_ok=True)

    # 构造日志文件路径
    log_file_path = main_folder / 'error_log.txt'
    logging.basicConfig(filename=log_file_path, level=logging.ERROR, 
    format='%(asctime)s:%(levelname)s:%(message)s')
    
    token = getToken()
    total_num = getTotalNum(token)
    num_workers = multiprocessing.cpu_count()
    batch_size_per_thread = total_num // num_workers
    remainder = total_num % num_workers

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as executor:
        futures = []
        for i in range(num_workers):
            skip_start = i * batch_size_per_thread
            total_for_thread = batch_size_per_thread + (remainder if i == num_workers - 1 else 0)

            future = executor.submit(data_fetching_thread, token, skip_start, batch_size_per_thread, i, total_for_thread)
            futures.append(future)

        concurrent.futures.wait(futures)

    print("Data has been fetched and saved to CSV files.")

if __name__ == "__main__":
    main()