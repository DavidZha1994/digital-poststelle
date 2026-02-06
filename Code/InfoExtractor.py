"""InfoExtractor.py - Document and Image Content Extraction Module

This module provides functionality for extracting and processing information from various file types,
including documents, images, compressed files, and more. It uses machine learning models for
image captioning and document analysis.

Author: Yu Zha (Machine Learning Researcher at Jaeger Gruppe)
License: MIT
"""

import warnings

# Suppress unnecessary warnings
warnings.filterwarnings("ignore", category=UserWarning, module="transformers")
warnings.filterwarnings("ignore", category=UserWarning, module="torch")

# Document processing libraries
from striprtf.striprtf import rtf_to_text
from docx import Document
from extract_msg import Message
from bs4 import BeautifulSoup
from pptx import Presentation
import chardet
import re
import csv
import openpyxl
import vobject
import fitz  # PyMuPDF

# Image processing libraries
from pdf2image import convert_from_path, convert_from_bytes
import cv2
from pillow_heif import register_heif_opener
from PIL import Image, ImageFile
Image.MAX_IMAGE_PIXELS = None  # Remove pixel limit for large images
ImageFile.LOAD_TRUNCATED_IMAGES = True  # Allow loading of truncated images

# File handling libraries
import tempfile
import zipfile
import rarfile
import py7zr
import os
os.environ["TOKENIZERS_PARALLELISM"] = "false"  # Disable tokenizer parallelism
from pathlib import Path
import random
from tqdm import tqdm

# ML libraries
import torch
from transformers import AutoProcessor, BlipProcessor, BlipForConditionalGeneration, Blip2ForConditionalGeneration, pipeline


class ModelManager:
    """
    Manages the loading and caching of machine learning models for image captioning and document analysis.
    
    This class provides efficient model management by caching loaded models to avoid
    repeated loading of the same models, which can be time-consuming and resource-intensive.
    
    Attributes:
        device (torch.device): The device (CPU/GPU/MPS) to load the models onto.
        model_and_processor_cache (dict): Cache for storing loaded models and processors.
        nlp_pipeline_cache (pipeline): Cache for the document QA pipeline.
    """
    def __init__(self, device):
        """
        Initialize the ModelManager with the specified device.
        
        Args:
            device (torch.device): The device to load models onto (cuda, cpu, or mps).
        """
        self.device = device
        self.model_and_processor_cache = {}
        self.nlp_pipeline_cache = None

    def get_model_and_processor(self, choice):
        """
        Load and return the image captioning model and processor based on the choice.
        
        Models are cached to avoid reloading the same model multiple times.
        
        Args:
            choice (int): Model selection:
                1 - Salesforce/blip-image-captioning-large
                2 - Salesforce/blip2-opt-2.7b
                3 - moranyanuka/blip-image-captioning-large-mocha
        
        Returns:
            tuple: (processor, model) for the selected model
            
        Raises:
            ValueError: If an unsupported choice is provided
        """
        print('loading model...')
        key = f"choice_{choice}"
        if key not in self.model_and_processor_cache:
            if choice == 1:
                processor = BlipProcessor.from_pretrained('Salesforce/blip-image-captioning-large')
                model = BlipForConditionalGeneration.from_pretrained('Salesforce/blip-image-captioning-large').to(self.device)
            elif choice == 2:
                processor = AutoProcessor.from_pretrained('Salesforce/blip2-opt-2.7b')
                model = Blip2ForConditionalGeneration.from_pretrained('Salesforce/blip2-opt-2.7b').to(self.device)
            elif choice == 3:
                processor = BlipProcessor.from_pretrained('moranyanuka/blip-image-captioning-large-mocha')
                model = BlipForConditionalGeneration.from_pretrained('moranyanuka/blip-image-captioning-large-mocha').to(self.device)
            else:
                raise ValueError(f"Unsupported choice: {choice}")
            self.model_and_processor_cache[key] = (processor, model)
        print('model has been loaded.')
        return processor, model
    
    def get_nlp_pipeline(self):
        """
        Load and return the document question-answering pipeline.
        
        The pipeline is cached to avoid reloading.
        
        Returns:
            pipeline: The document question-answering pipeline
        """
        if self.nlp_pipeline_cache is None:
            self.nlp_pipeline_cache = pipeline(
                "document-question-answering",
                model="impira/layoutlm-document-qa",
            )
        return self.nlp_pipeline_cache
    
def check_file_integrity(file_path):
    """
    Checks if a PDF file is valid and can be properly opened.
    
    This function attempts to open a PDF file and convert its first page to an image
    to verify that the file is not corrupted.
    
    Args:
        file_path (str or Path): Path to the PDF file to check
        
    Returns:
        bool: True if the file is valid, False otherwise or if an exception occurs
    """
    extension = Path(file_path).suffix.lstrip('.').lower()
    if extension.lower() == 'pdf':
        try:
            with fitz.open(file_path) as doc:
                if len(doc) > 0:
                    image = convert_from_path(file_path, first_page=1, last_page=1, size=(3000,))[0]
                    if image:
                        return True
        except Exception as e:
            print(f"File integrity check failed for {file_path}: {e}")
            return False
    
def analyze_pdf_features(pdf_path):
    """
    Analyzes the features of a PDF file to determine its characteristics.
    
    This function extracts text length, image count, and graphics count from the first page
    of a PDF file to help classify the document type.
    
    Args:
        pdf_path (str or Path): Path to the PDF file to analyze
        
    Returns:
        tuple: (text_length, image_count, graphics_count) - metrics about the PDF content
    """
    doc = fitz.open(pdf_path)
    text_length = 0
    image_count = 0
    graphics_count = 0

    for page in doc:
        text = page.get_text("text")
        text_length += len(text.replace("\n", ""))
        image_list = page.get_images(full=True)
        image_count += len(image_list)
        drawings = page.get_drawings() 
        graphics_count += len(drawings)
        break  # Only analyze the first page
    
    # Commented metrics calculations for potential future use
    # text_density = text_length# / (3000 * len(doc)) if len(doc) > 0 else 0
    # avg_images_per_page = image_count# / len(doc) if len(doc) > 0 else 0
    # avg_graphics_per_page = graphics_count# / len(doc) if len(doc) > 0 else 0
    
    doc.close()
    
    return text_length, image_count, graphics_count

def analyze_pdf(pdf_path):
    """
    Classifies a PDF document based on its content features.
    
    This function determines whether a PDF is a CAD drawing, scanned document,
    text document, or an unknown type based on text length, image count, and graphics count.
    
    Args:
        pdf_path (str or Path): Path to the PDF file to analyze
        
    Returns:
        str: Classification result - "cad", "scan", "doc", or "unknown"
    """
    text_length, image_count, graphics_count = analyze_pdf_features(pdf_path)

    if graphics_count > 10000:  # High vector graphics count, likely a CAD file
        return "cad"
    elif text_length == 0 and image_count == 1 and graphics_count <= 100:
        return "scan"
    elif text_length > 100 and graphics_count < 10000:
        return "doc"
    else:
        return "unknown"


def caption_image(image, choice, device, processor = None, model = None):
    """
    Generates a descriptive caption for an image using a pre-trained model.
    
    Args:
        image (PIL.Image): The image to caption
        choice (int): The model choice (1, 2, or 3)
        device (torch.device): The device to run inference on
        processor (optional): The image processor for the model
        model (optional): The pre-trained captioning model
        
    Returns:
        str: The generated caption for the image
    """
    text = "a photo of" if choice != 2 else "what is in the picture?"
    inputs = processor(image, text, return_tensors="pt").to(device)
    out = model.generate(**inputs, max_new_tokens=100)
    caption = processor.decode(out[0], skip_special_tokens=True).strip()
    return caption


def adjust_image_size(image, size=(1920, 1080)):
    """
    Resizes an image while maintaining its aspect ratio.
    
    This function ensures that the image dimensions do not exceed the specified maximum size
    while preserving the original aspect ratio.
    
    Args:
        image (PIL.Image): The image to resize
        size (tuple): Maximum dimensions (width, height) or single dimension
        
    Returns:
        PIL.Image: The resized image
    """
    original_width, original_height = image.size
    max_width = float('inf')
    max_height = float('inf')
    
    if len(size) == 1:
        max_width = size[0]
    elif len(size) >= 2:
        max_width, max_height = size[0], size[1]
    
    ratio = min(max_width / original_width, max_height / original_height)

    if ratio >= 1:
        return image

    new_width = int(original_width * ratio)
    new_height = int(original_height * ratio)

    resized_image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
    return resized_image


def process_compressed_file(compressed_file_path, choice, device, text_length, processor=None, model=None, nlp_pipeline=None):
    """
    Extracts and processes files from compressed archives (zip, rar, 7z).
    
    This function extracts all files from a compressed archive to a temporary directory
    and processes each file to extract its content.
    
    Args:
        compressed_file_path (str or Path): Path to the compressed file
        choice (int): The model choice for image captioning
        device (torch.device): The device to run inference on
        text_length (int): Maximum length of extracted text
        processor (optional): The image processor for captioning
        model (optional): The pre-trained captioning model
        nlp_pipeline (optional): The document QA pipeline
        
    Returns:
        list: List of strings containing extracted content from each file
    """
    compressed_file_path = Path(compressed_file_path) 
    extension = compressed_file_path.suffix.lstrip('.').lower()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir_path = Path(temp_dir)
        try:
            if extension == 'zip':
                with zipfile.ZipFile(compressed_file_path, 'r') as z:
                    z.extractall(path=temp_dir_path)

            elif extension == 'rar':
                with rarfile.RarFile(compressed_file_path, 'r') as r:
                    r.extractall(path=temp_dir_path)

            elif extension == '7z':
                with py7zr.SevenZipFile(compressed_file_path, mode='r') as archive:
                    archive.extractall(path=temp_dir_path)

        except (zipfile.BadZipFile, rarfile.BadRarFile, py7zr.SevenZipFileError) as e:
            return [f'beschädigte komprimierte Datei']

        attachment_contents = []
        for file_path in temp_dir_path.rglob('*'):
            if file_path.is_file():
                attachment_contents.append(f'Name der komprimierten Datei: {file_path.name}, Inhalt: {process_file(file_path, choice, device, text_length, processor, model, nlp_pipeline)}')
        return attachment_contents


def process_file(file_path, choice, device, text_length, processor, model, nlp_pipeline):
    """
    Processes a file to extract its content based on file type.
    
    This function handles various file types including documents, images, videos,
    and compressed files. It uses appropriate methods for each file type to extract
    meaningful content or generate descriptions.
    
    Args:
        file_path (Path): Path to the file to process
        choice (int): The model choice for image captioning
        device (torch.device): The device to run inference on
        text_length (int): Maximum length of extracted text
        processor: The image processor for captioning
        model: The pre-trained captioning model
        nlp_pipeline: The document QA pipeline
        
    Returns:
        str: Extracted or generated content from the file
    """

    def clean_text(text):
        """
        Cleans and normalizes extracted text.
        
        Args:
            text (str): The text to clean
            
        Returns:
            str: Cleaned text, truncated to text_length if specified
        """
        text = text.replace('\n', ' ').replace('\r', ' ').replace('--', '-').replace('__', '_').replace('\\', '')
        text = re.sub(r'\s+', ' ', text)
        return text[:text_length] if text_length else text
    
    def extract_frames_from_video(video_path, num_frames=5):
        """
        Extracts representative frames from a video file.
        
        Args:
            video_path (Path): Path to the video file
            num_frames (int): Number of frames to extract
            
        Returns:
            list: List of extracted video frames as numpy arrays
        """
        random.seed(42)
        cap = cv2.VideoCapture(str(video_path))
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        selected_frames = random.sample(range(frame_count), num_frames)
        frames = []
        for frame_number in selected_frames:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
            success, frame = cap.read()
            if success:
                frames.append(frame)
        return frames

    if file_path.name.startswith('._') or file_path.name.startswith('~$'):
        return

    extension = file_path.suffix.lstrip('.').lower()

    # PDF or oxps Extensions
    if extension in ['pdf', 'oxps']:
        if extension == 'pdf':
            if check_file_integrity(file_path):
                document_type = analyze_pdf(file_path)
                if document_type == 'doc':
                    doc = fitz.open(file_path)
                    text = ""
                    for page in doc:
                        text += page.get_text()
                    doc.close()
                    if text.strip():
                        return "Direkt extrahierter Inhalt: " + clean_text(text)

                elif document_type == 'scan':
                    raw_image = convert_from_path(file_path, first_page=1, last_page=1, size=(3000,))[0]
                    questions = ['what is titel of this document?']
                    answers = []
                    for question in questions:
                        answer = nlp_pipeline(
                            raw_image,
                            question
                        )
                        if answer and answer[0]['answer']:
                            answers = "Frage: " + question + ", Antwort: " + answer[0]['answer']
                        else:
                            answers = "Frage: " + question + ", Antwort: Keine Antwort gefunden."
                    return answers
                elif document_type == 'cad' or document_type == 'unknown':
                    raw_image = convert_from_path(file_path, first_page=1, last_page=1, size=(3000,))[0]
                    caption = caption_image(raw_image, choice, device, processor, model)
                    return clean_text(caption)
            else:
                return "beschädigte Datei"

        elif extension == 'oxps':
            doc = fitz.open(file_path)
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            if text.strip():
                return clean_text(text)
            else:
                page = doc.load_page(0)
                image = page.get_pixmap()
                image_file_path = 'temp_image.png'
                image.save(image_file_path, 'png')
                raw_image = Image.open(image_file_path).convert('RGB')
                adjusted_image = adjust_image_size(raw_image, (3000,))
                caption = caption_image(adjusted_image, choice, device, processor, model)
                return clean_text(caption)

    # Image Extensions
    elif extension in ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'tif', 'tiff', 'jfif', 'heic']:
        if extension == 'heic':
            register_heif_opener()
            raw_image = Image.open(file_path).convert('RGB')
            adjusted_image = adjust_image_size(raw_image, (3000,))
        else:
            raw_image = Image.open(file_path).convert('RGB')
            adjusted_image = adjust_image_size(raw_image, (3000,))
        caption = clean_text(caption_image(adjusted_image, choice, device, processor, model))
        return caption

    elif extension in ['mp4', 'mov']:
        extracted_frames = extract_frames_from_video(file_path)
        captions = [clean_text(caption_image(frame, choice, device, processor, model)) for frame in extracted_frames]
        return '; '.join(captions)

    # GAEB Extensions
    elif extension in ['x81', 'x82', 'x83', 'x84', 'x86', 'd11', 'd81', 'd82', 'd83', 'd84', 'p81', 'p83', 'p84', 'p86']:
        return "GAEB Datei"

    # Text Extensions
    elif extension in ['rtf', 'docx', 'xlsx', 'pptx', 'txt', 'msg', 'xml', 'ics', 'xlsm']:
        if extension == 'rtf':
            with open(file_path, 'r', errors='ignore') as file:
                rtf_text = file.read()
                text = rtf_to_text(rtf_text)
                return clean_text(text)
            
        elif extension == 'docx':
            doc = Document(file_path)
            text = ' '.join([para.text for para in doc.paragraphs])
            return clean_text(text)
        
        elif extension == 'msg':
            with open(file_path, 'rb') as file:
                msg = Message(file)
                subject = msg.subject
                body = msg.body
            text = f"Subject: {subject}\n\n{body}"
            return clean_text(text)
        
        elif extension in ['txt', 'xml']:
            with open(file_path, 'rb') as file:
                raw_data = file.read()
                result = chardet.detect(raw_data)
                encoding = result['encoding']
            with open(file_path, 'r', encoding=encoding) as file:
                text = file.read()
                return clean_text(text)
            
        elif extension == 'ics':
            with open(file_path, 'r') as ics_file:
                ics_text = ics_file.read()
            cal = vobject.readOne(ics_text)
            event_texts = []
            for component in cal.components():
                if component.name == 'VEVENT':
                    event_texts.append(f'Summary: {component.summary.value}')
            return clean_text(' '.join(event_texts))
        
        elif extension in ['xlsx', 'xlsm']:
            try:
                workbook = openpyxl.load_workbook(file_path, data_only=True, read_only=True)
                all_text = []
                for sheet in workbook:
                    for row in sheet.iter_rows(values_only=True):
                        all_text.append(' '.join([str(cell) if cell is not None else '' for cell in row]))
                workbook.close()

                return clean_text(' '.join(all_text))
            except Exception as e:
                return "unlesbare Excel-Datei" 
        # Add other text file processing as needed

    # Web Extensions
    elif extension in ['html', 'htm']:
        with open(file_path, 'rb') as file:
            raw_data = file.read()
            result = chardet.detect(raw_data)
            encoding = result['encoding']

        with open(file_path, 'r', encoding=encoding) as file:
            html_content = file.read()


        soup = BeautifulSoup(html_content, 'lxml')
        text = soup.get_text()
        cleaned_text = '\n'.join([line.strip() for line in text.splitlines() if line.strip()])
        return clean_text(cleaned_text)

    # PowerPoint Extensions
    elif extension in ['pptx', 'ppt']:
        try:
            prs = Presentation(file_path)
            all_text = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text"):
                        all_text.append(shape.text)
            return clean_text(' '.join(all_text))
        except Exception as e:
            return "unlesbare PowerPoint-Datei"

    # Vector Graphic Extensions
    elif extension in ['wmf', 'emz', 'eps']:
        return "Vektorgrafik"

    # Design Extensions
    elif extension in ['dwg', 'off']:
        return "Entwurfszeichnungen"

    # Microsoft Project Extensions
    elif extension in ['mpp', 'mpx']:
        return "microsoft project Datei"

    # Zip Extensions
    elif extension in ['zip', '7z', 'rar']:

        return  process_compressed_file(file_path, choice, device, text_length, processor, model, nlp_pipeline)

    # Unsupported Extensions
    else:
        return "Nicht unterstützter Dateityp."

    # Add additional specific code for each file type here


def read_processed_files(output_csv):
    """
    Reads a list of already processed files from a CSV file.
    
    This function helps to avoid reprocessing files that have already been processed
    in previous runs of the program.
    
    Args:
        output_csv (str or Path): Path to the CSV file containing processed file information
        
    Returns:
        set: A set of file paths that have already been processed
    """
    output_csv_path = Path(output_csv)
    if not output_csv_path.exists():
        return set()
    with output_csv_path.open('r', encoding='utf-8') as csvfile:
        reader = csv.reader(csvfile)
        processed_files = {row[0] for row in reader if row}
    return processed_files

def process_files_in_directory(directory, output_csv, choice, device, text_length, processor, model, nlp_pipeline):
    """
    Processes all files in a directory and its subdirectories, extracting content based on file type.
    
    This function walks through a directory structure, processes each file using the appropriate
    method based on its type, and saves the results to a CSV file. It tracks progress with a
    progress bar and avoids reprocessing files that have already been processed.
    
    Args:
        directory (Path): The directory containing files to process
        output_csv (str or Path): Path to the CSV file where results will be saved
        choice (int): The model choice for image captioning
        device (torch.device): The device to run inference on
        text_length (int): Maximum length of extracted text
        processor: The image processor for captioning
        model: The pre-trained captioning model
        nlp_pipeline: The document QA pipeline
    """
    processed_files = read_processed_files(output_csv)
    ignore_files = {'.DS_Store', 'Thumbs.db'} 
    all_files = [file for file in directory.rglob('*') if file.is_file() and file.name not in ignore_files]

    processed_files_relative = {Path(file) for file in processed_files}

    remaining_files = [file for file in all_files if file not in processed_files_relative]

    total_files = len(all_files)
    num_processed_files = len(processed_files)
    
    with tqdm(total=total_files, desc="Initialising") as pbar:
        pbar.update(num_processed_files)
        for file_path in remaining_files:
            file_name_fixed_length = file_path.name[:25].ljust(25)
            pbar.set_description(f"Processing {file_name_fixed_length}")
            processed_text = process_file(file_path, choice, device, text_length, processor, model, nlp_pipeline)
            write_results_to_csv((str(file_path), processed_text), output_csv, mode='a')
            pbar.update(1)
            pbar.refresh()


def write_results_to_csv(result, output_csv, mode='a'):
    """
    Writes processing results to a CSV file.
    
    This function saves the file path and its processed content to a CSV file,
    creating the file and header row if necessary.
    
    Args:
        result (tuple): A tuple containing (file_path, processed_text)
        output_csv (str or Path): Path to the CSV file where results will be saved
        mode (str): File opening mode ('a' for append, 'w' for write)
    """
    output_csv_path = Path(output_csv)
    with output_csv_path.open(mode, newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile, quoting=csv.QUOTE_ALL)

        if mode == 'a' and not output_csv_path.exists() or output_csv_path.stat().st_size == 0:
            writer.writerow(["File Path", "Processed Text"])

        writer.writerow(result)


if __name__ == "__main__":

    device = torch.device("cuda" if torch.cuda.is_available() else "mps")
    model_manager = ModelManager(device=device)

    choice = 3
    text_length = 600
    processor, model = model_manager.get_model_and_processor(choice)
    nlp_pipeline = model_manager.get_nlp_pipeline()

    directory = Path('Dataset/JaegerCloud_Data_2024/attachments')
    save_dir = Path('Dataset/JaegerCloud_Data_2024')
    output_csv = save_dir / 'processed_texts.csv'

    process_files_in_directory(directory, output_csv, choice, device, text_length, processor, model, nlp_pipeline)
