import warnings
import time
warnings.filterwarnings("ignore", category=UserWarning, module="transformers")
warnings.filterwarnings("ignore", category=UserWarning, module="torch")

# 文本处理相关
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

from pdf2image import convert_from_path
import cv2
from pillow_heif import register_heif_opener
from PIL import Image, ImageFile
Image.MAX_IMAGE_PIXELS = None
ImageFile.LOAD_TRUNCATED_IMAGES = True

from multiprocessing import Process, Queue, Semaphore, Barrier, current_process, Manager, Value, Lock
import multiprocessing
from queue import Empty
import tempfile
import zipfile
import rarfile
import py7zr
import os
os.environ["TOKENIZERS_PARALLELISM"] = "false"
from pathlib import Path

import random

from tqdm import tqdm

import torch
from transformers import AutoProcessor, BlipProcessor, BlipForConditionalGeneration, Blip2ForConditionalGeneration, pipeline


class ModelManager:
    def __init__(self, device):
        self.device = device
        self.model_and_processor_cache = {}
        self.nlp_pipeline_cache = None

    def get_model_and_processor(self, choice):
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
        return processor, model
    
    def get_nlp_pipeline(self):
        if self.nlp_pipeline_cache is None:
            self.nlp_pipeline_cache = pipeline(
                "document-question-answering",
                model="impira/layoutlm-document-qa",
            )
        return self.nlp_pipeline_cache
    
def check_file_integrity(file_path):
    extension = Path(file_path).suffix.lstrip('.').lower()
    if extension.lower() == 'pdf':
        try:
            with fitz.open(file_path) as doc:
                if len(doc) > 0:
                    image = convert_from_path(file_path, first_page=1, last_page=1)[0]
                    if image:
                        return True
        except Exception as e:
            print(f"File integrity check failed for {file_path}: {e}")
            return False
    
def analyze_pdf_features(pdf_path):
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
        break
    
    # text_density = text_length# / (3000 * len(doc)) if len(doc) > 0 else 0
    # avg_images_per_page = image_count# / len(doc) if len(doc) > 0 else 0
    # avg_graphics_per_page = graphics_count# / len(doc) if len(doc) > 0 else 0
    
    doc.close()
    
    return text_length, image_count, graphics_count

def analyze_pdf(pdf_path):
    text_length, image_count, graphics_count = analyze_pdf_features(pdf_path)

    if graphics_count > 10000:  # 高矢量图形计数，可能是CAD文件
        return "cad"
    elif text_length == 0 and image_count == 1 and graphics_count <= 100:
        return "scan"
    elif text_length > 100 and graphics_count < 10000:
        return "doc"
    else:
        return "unknown"


def caption_image(image, choice, device, processor = None, model = None):
    if image.mode != 'RGB':
        image = image.convert('RGB')
    text = "a photo of" if choice != 2 else "what is in the picture?"
    inputs = processor(image, text, return_tensors="pt").to(device)
    out = model.generate(**inputs, max_new_tokens=100)
    caption = processor.decode(out[0], skip_special_tokens=True).strip()
    return caption


def adjust_image_size(image, size=(1920, 1080)):
    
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


def process_compressed_file(compressed_file_path, choice, device, text_length, processor, model, nlp_pipeline, semaphore):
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
                attachment_contents.append(f'Name der komprimierten Datei: {file_path.name}, Inhalt: {process_file(file_path, choice, device, text_length, processor, model, nlp_pipeline, semaphore)}')
        return attachment_contents


def process_file(file_path, choice, device, text_length, processor, model, nlp_pipeline, semaphore):

    def clean_text(text):
        text = text.replace('\n', ' ').replace('\r', ' ').replace('--', '-').replace('__', '_').replace('\\', '')
        text = re.sub(r'\s+', ' ', text)
        return text[:text_length] if text_length else text
    
    def extract_frames_from_video(video_path, num_frames=5):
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
                        break
                    doc.close()
                    if text.strip():
                        return "Direkt extrahierter Inhalt: " + clean_text(text)

                elif document_type == 'scan':
                    with semaphore:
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
                    with semaphore:
                        caption = caption_image(raw_image, choice, device, processor, model)
                        return clean_text(caption)
            else:
                return "beschädigte Datei"

        elif extension == 'oxps':
            doc = fitz.open(file_path)
            text = ""
            for page in doc:
                text += page.get_text()
                break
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
                with semaphore:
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
        with semaphore:
            caption = clean_text(caption_image(adjusted_image, choice, device, processor, model))
            return caption

    elif extension in ['mp4', 'mov']:
        extracted_frames = extract_frames_from_video(file_path)
        captions = []
        for frame in extracted_frames:
            with semaphore:
                caption = caption_image(frame, choice, device, processor, model)
                captions.append(caption)

        combined_captions = '; '.join(captions)
        return clean_text(combined_captions) 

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

        return  process_compressed_file(file_path, choice, device, text_length, processor, model, nlp_pipeline, semaphore)

    # Unsupported Extensions
    else:
        return "Nicht unterstützter Dateityp."

    # Add additional specific code for each file type here


def read_processed_files(output_csv):
    output_csv_path = Path(output_csv)
    if not output_csv_path.exists():
        return set()
    with output_csv_path.open('r', encoding='utf-8') as csvfile:
        reader = csv.reader(csvfile)
        processed_files = {Path(row[0]) for row in reader if row}
    return processed_files


def process_file_in_process(task_queue, progress_dict, choice, text_length, semaphore, barrier, lock, output_csv):
    device = torch.device("cuda" if torch.cuda.is_available() else "mps")
    model_manager = ModelManager(device=device)
    processor, model = model_manager.get_model_and_processor(choice)
    nlp_pipeline = model_manager.get_nlp_pipeline()
    
    barrier.wait()

    proc_name = current_process().name
    print(f'{proc_name}: Model loaded')
    
    while True:
        try:
            file_path = task_queue.get_nowait()
        except Empty:
            break
        processed_text = process_file(file_path, choice, device, text_length, processor, model, nlp_pipeline, semaphore)
        write_results_to_csv((str(file_path), processed_text), output_csv, mode='a')
        
        with lock:
            progress_dict['description'] = f'{proc_name} is processing {file_path.name}'#[:30].ljust(30)
            progress_dict['processed_count'] += 1


def process_files_in_directory_concurrently(directory, output_csv, choice, text_length, max_processes, max_semaphore):
    processed_files = read_processed_files(output_csv)
    all_files = [file for file in Path(directory).rglob('*') if file.is_file() and file.name not in {'.DS_Store', 'Thumbs.db'}]

    task_queue = Queue()
    semaphore = Semaphore(max_semaphore)
    barrier = Barrier(max_processes + 1)
    lock = Lock()
    manager = Manager()
    total_processed_files = len(processed_files)
    total_files = len(all_files)
    progress_dict = manager.dict(description = 'Initializing', processed_count=total_processed_files)

    for file in all_files:
        if file not in processed_files:
            task_queue.put(file)
            
    processes = []

    for _ in range(max_processes):
        proc = Process(target=process_file_in_process, args=(task_queue, progress_dict, choice, text_length, semaphore, barrier, lock, output_csv))
        processes.append(proc)
        proc.start()

    barrier.wait()

    with tqdm(total=total_files) as pbar:
        while any(p.is_alive() for p in processes):
            pbar.update(progress_dict['processed_count'] - pbar.n)
            test = progress_dict['description']
            pbar.set_description(progress_dict['description'])
            pbar.refresh()
            time.sleep(1)

    for proc in processes:
        proc.join()


def write_results_to_csv(result, output_csv, mode='a'):
    output_csv_path = Path(output_csv)
    with output_csv_path.open(mode, newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile, quoting=csv.QUOTE_ALL)

        if mode == 'a' and not output_csv_path.exists() or output_csv_path.stat().st_size == 0:
            writer.writerow(["File Path", "Processed Text"])

        writer.writerow(result)


if __name__ == "__main__":
    multiprocessing.set_start_method('spawn')
    choice = 3 
    text_length = 600
    max_processes = 3
    max_semaphore = 2

    directory = Path('Dataset/JaegerCloud_Data_2024/attachments')
    save_dir = Path('Dataset/JaegerCloud_Data_2024')
    output_csv = save_dir / 'processed_texts_filtered.csv'
    
    process_files_in_directory_concurrently(directory, output_csv, choice, text_length, max_processes, max_semaphore)
