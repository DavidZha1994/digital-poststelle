from pathlib import Path
import sys
import argparse
import time
from extract_msg import Message
import email
from email import policy
from PIL import Image
import io

current_script_path = Path(__file__).resolve()
current_dir = current_script_path.parent
sys.path.append(str(current_dir))

from InfoExtractor import *
from prepare_data import *
from prepare_datasets import *
from train_pl import *

class ModelLoader:
    def __init__(self, model_path, device, choice):
        self.device = device
        self.choice = choice

        print("Preload all models...")

        self.text_classifier = TextClassificationModel.load_from_checkpoint(model_path)
        self.text_classifier.eval()
        self.text_classifier.to(device)

        self.tokenizer = AutoTokenizer.from_pretrained('bert-base-german-cased')

        self.model_manager = ModelManager(device=device)
        self.processor, self.blip_model = self.model_manager.get_model_and_processor(choice)
        self.nlp_pipeline = self.model_manager.get_nlp_pipeline()
        
        self.encoders = joblib.load(f'{Path(__file__).parent}/train_data_encoders.pkl')
        self.major_label_encoder = self.encoders['major_label_encoder']
        self.minor_label_encoder = self.encoders['global_minor_label_encoder']
        
        print("All models are loaded")

def is_small_image(image_data, min_size=200):
    try:
        image = Image.open(io.BytesIO(image_data))
        width, height = image.size
        return width < min_size or height < min_size
    except Exception as e:
        print(f"Error checking image size: {e}")
        return False

def email2text(email_path, model_loader, min_attachment_size, text_length):
    preprocess_start_time = time.time()
    file_suffix = email_path.suffix.lower()
    if file_suffix == '.msg':
        msg = Message(email_path)
        from_str = msg.headerDict['From'].replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        to_str = msg.headerDict['To'].replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        if 'Cc' in msg.headerDict:
            cc_str = msg.headerDict['Cc'].replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        else:
            cc_str = ''
        subject_str = msg.subject.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        body_str = msg.body.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        attachments_str = '; Anhänge:'

        if msg.attachments:
            attachments_info = []
            with tempfile.TemporaryDirectory() as temp_dir:
                for attachment in msg.attachments:
                    if str(attachment.type) == 'AttachmentType.DATA':
                        attachment_size = len(attachment.data) if hasattr(attachment, 'data') and attachment.data is not None else 0
                        if attachment_size >= min_attachment_size:
                            filename = attachment.longFilename
                            if filename.lower().endswith(('.jpg', '.jpeg', '.png', '.gif')):
                                if is_small_image(attachment.data):
                                    print(f"Skipping small image: {filename}")
                                    continue
                        
                            temp_file_path = Path(temp_dir) / filename
                            with open(temp_file_path, 'wb') as file:
                                file.write(attachment.data)
                            
                            attachments_info.append({
                                'filename': attachment.longFilename,
                                'path': temp_file_path,
                                'size': attachment_size
                            })
                for attachment in attachments_info:
                        print(f"Processing {attachment['filename']} at {attachment['path']}")
                        processed_text = process_file(
                            attachment['path'], 
                            model_loader.choice, 
                            model_loader.device, 
                            text_length, 
                            model_loader.processor, 
                            model_loader.blip_model, 
                            model_loader.nlp_pipeline
                        )
                        print(f"Processed Result: {processed_text}")
                        filename = attachment['filename']
                        attachments_str += f'{filename}: {processed_text};'

    elif file_suffix == '.eml':
        try:

            with open(email_path, 'rb') as file:
                msg = email.message_from_binary_file(file, policy=policy.default)

                from email.header import decode_header, make_header
                
                def decode_header_value(header_value):
                    if not header_value:
                        return ''
                    try:
                        return str(make_header(decode_header(header_value))).replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
                    except Exception as e:
                        print(f"Error decoding header: {str(e)}")
                        return header_value.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')

                from_str = decode_header_value(msg.get('From', ''))
                to_str = decode_header_value(msg.get('To', ''))
                cc_str = decode_header_value(msg.get('Cc', ''))
                subject_str = decode_header_value(msg.get('Subject', ''))
                attachments_str = '; Anhänge:'

                content = {}
                body_str = ''

                if msg.is_multipart():
                    all_attachments_info = []
                    with tempfile.TemporaryDirectory() as temp_dir:
                        for part in msg.walk():
                            content_type = part.get_content_type()
                            charset = part.get_content_charset()

                            if content_type.startswith('text'):
                                try:
                                    byte_content = part.get_payload(decode=True)
                                    if byte_content:
                                        if charset:
                                            try:
                                                text = byte_content.decode(charset)
                                            except UnicodeDecodeError:
                                                for enc in ['utf-8', 'latin1', 'iso-8859-1', 'cp1252']:
                                                    try:
                                                        text = byte_content.decode(enc)
                                                        print(f"Successfully decoded using {enc} instead of {charset}")
                                                        break
                                                    except UnicodeDecodeError:
                                                        continue
                                                else:
                                                    text = f"Failed to decode content using {charset}"
                                        else:
                                            try:
                                                text = byte_content.decode('utf-8')
                                            except UnicodeDecodeError:
                                                for enc in ['latin1', 'iso-8859-1', 'cp1252']:
                                                    try:
                                                        text = byte_content.decode(enc)
                                                        break
                                                    except UnicodeDecodeError:
                                                        continue
                                                else:
                                                    text = "Failed to decode content"
                                        content[content_type] = text

                                        if content_type == 'text/plain':
                                            body_str += text.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
                                except Exception as e:
                                    print(f"Error processing text part: {str(e)}")

                            elif part.get_filename():
                                try:
                                    filename = part.get_filename()
                                    if not filename:
                                        continue
                                    
                                    if isinstance(filename, str):
                                        filename = decode_header_value(filename)
                                    
                                    attachment_data = part.get_payload(decode=True)
                                    if not attachment_data:
                                        continue
                                        
                                    attachment_size = len(attachment_data)
                                    
                                    if attachment_size >= min_attachment_size:
                                        if filename.lower().endswith(('.jpg', '.jpeg', '.png', '.gif')):
                                            if is_small_image(attachment_data):
                                                print(f"Skipping small image: {filename}")
                                                continue
                                        
                                        temp_file_path = Path(temp_dir) / filename
                                        with open(temp_file_path, 'wb') as f:
                                            f.write(attachment_data)
                                        
                                        all_attachments_info.append({
                                            'filename': filename,
                                            'path': temp_file_path,
                                            'size': attachment_size
                                        })
                                except Exception as e:
                                    print(f"Error processing attachment: {str(e)}")
                        
                        for attachment in all_attachments_info:
                            try:
                                print(f"Processing {attachment['filename']} at {attachment['path']}")
                                processed_text = process_file(
                                    attachment['path'], 
                                    model_loader.choice, 
                                    model_loader.device, 
                                    text_length, 
                                    model_loader.processor, 
                                    model_loader.blip_model, 
                                    model_loader.nlp_pipeline
                                )
                                print(f"Processed Result: {processed_text}")
                                filename = attachment['filename']
                                attachments_str += f'{filename}: {processed_text};'
                            except Exception as e:
                                print(f"Error processing file {attachment['filename']}: {str(e)}")
                else:
                    try:
                        content_type = msg.get_content_type()
                        charset = msg.get_content_charset()
                        print(f"Single Content Type: {content_type}, Charset: {charset}")
                        
                        byte_content = msg.get_payload(decode=True)
                        if byte_content:
                            try:
                                if charset:
                                    text = byte_content.decode(charset)
                                else:
                                    text = byte_content.decode('utf-8')
                            except UnicodeDecodeError:
                                for enc in ['latin1', 'iso-8859-1', 'cp1252']:
                                    try:
                                        text = byte_content.decode(enc)
                                        print(f"Successfully decoded using {enc}")
                                        break
                                    except UnicodeDecodeError:
                                        continue
                                else:
                                    text = f"Failed to decode content"
                            
                            content[content_type] = text
                            if content_type.startswith('text'):
                                body_str = text.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
                    except Exception as e:
                        print(f"Error processing non-multipart message: {str(e)}")
        except Exception as e:
            print(f"Error processing EML file: {str(e)}")
            raise

    full_text = (
                f'Von: {from_str}'
                f'{("; An: " + to_str) if to_str else ""}'
                f'{cc_str}'
                f'{("; Betreff: " + subject_str) if subject_str else ""}'
                f'{("; " + body_str) if body_str else ""}'
            )
    cleaned_layers = clean_and_mark_emails(full_text)
    text = '; '.join(cleaned_layers) + attachments_str 
    preprocess_end_time = time.time()
    preprocess_time = preprocess_end_time - preprocess_start_time

    inference_start_time = time.time()
    encoded_input = model_loader.tokenizer(
        text, 
        padding='max_length', 
        max_length=1200,
        truncation=True, 
        return_tensors='pt'
    )
    
    with torch.no_grad():
        inputs = {key: value.to(model_loader.device) for key, value in encoded_input.items()}
        major_logits, minor_logits_dict = model_loader.text_classifier(inputs)
    inference_end_time = time.time()
    inference_time = inference_end_time - inference_start_time

    major_label_encoder = model_loader.major_label_encoder
    minor_label_encoder = model_loader.minor_label_encoder
    major_label_map = {
        '10': '10 Vertrag, Angebot',
        '20': '20 Dokumentation Baustelle',
        '30': '30 Schriftverkehr AG',
        '40': '40 Abrechnung AG',
        '50': '50 Nachunternehmer',
        '60': '60 Lieferant',
        '70': '70 Allgemein'
    }

    major_labels = map_major_labels(major_logits, major_label_encoder, major_label_map)
    minor_labels = map_minor_labels(minor_logits_dict, minor_label_encoder, major_label_map)

    print(f'Preprocessing time (from mail to text): {preprocess_time:.3f}s')
    print(f'Reasoning time (from text to classification result): {inference_time:.3f}s')
    
    results = {
        'preprocess_time': preprocess_time,
        'inference_time': inference_time,
        'full_text': text,
        'major_labels': major_labels,
        'minor_labels': minor_labels
    }

    return results

def map_major_labels(major_logits, major_label_encoder, major_label_map):

    topk_vals, topk_indices = torch.sort(major_logits, descending=True, dim=1)

    topk_indices = topk_indices[0].tolist()
    topk_labels = major_label_encoder.inverse_transform(topk_indices)
    topk_vals = topk_vals[0].tolist()

    major_labels_info = []
    for label, score in zip(topk_labels, topk_vals):
        major_labels_info.append({
            "label": major_label_map[str(label)],
            "score": round(score, 2)
        })

    print("Top 3 predicted major labels with scores:")
    for label, score in zip(topk_labels, topk_vals):
        print(f"Predicted original label: {major_label_map[label]}: with score: {score:.2f}")

    return major_labels_info


def map_minor_labels(minor_logits_dict, minor_label_encoder, major_label_map):
    major_to_minor_map = {}
    start_label = 0
    minor_labels_info = {}

    for major_class in range(7):
        if str(major_class) in minor_logits_dict:
            logits = minor_logits_dict[str(major_class)]
            num_labels = logits.shape[-1]
            major_to_minor_map[major_class] = list(range(start_label, start_label + num_labels))
            start_label += num_labels
        else:
            start_label += 1

    for major_class, logits in minor_logits_dict.items():
        if int(major_class) in major_to_minor_map:
            topk_values, topk_indices = torch.sort(logits.squeeze(), descending=True)

            print(f"Major class: {major_label_map[str((int(major_class)+1)*10)]}")
            minor_labels_details = []
            for value, index in zip(topk_values, topk_indices):
                original_label_index = major_to_minor_map[int(major_class)][index.item()]
                original_label = minor_label_encoder.inverse_transform([original_label_index])[0]
                minor_labels_details.append({
                    "original_label": original_label,
                    "score": round(value.item(), 2)
                })
            print(f"Predicted original label: {original_label} with score: {value.item()}")
            minor_labels_info[major_label_map[str((int(major_class)+1)*10)]] = minor_labels_details

    return minor_labels_info



if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Process email files to extract text and handle attachments.")
    parser.add_argument('--email_path', type=str, default="Code/Text Classification/bert_overlap_split_bilstm/Re- 24008 The Tide (BF115) - Grundausbau Digital Art Museum - Fliesenspiegel- fehlende Angaben.eml", help='Path to the email file')
    parser.add_argument('--model_path', type=str, default="Code/Text Classification/bert_overlap_split_bilstm/checkpoints/20240522-130639/best-checkpoint.ckpt", help='Path to the model file')
    parser.add_argument('--min_attachment_size', type=int, default=1024, help='Minimum attachment size to process')
    parser.add_argument('--choice', type=int, default=3, help='Model choice number')
    parser.add_argument('--text_length', type=int, default=600, help='Maximum text length for processing')
    parser.add_argument('--device', default=None, help='Compute device (cuda, mps, or cpu)')
    

    args = parser.parse_args()

    if args.device is None:
        args.device = "cuda" if torch.cuda.is_available() else "mps"
    device = torch.device(args.device)

    model_loader = ModelLoader(args.model_path, device, args.choice)
    
    results = email2text(
        Path(args.email_path),
        model_loader,
        args.min_attachment_size,
        args.text_length
    )
    print(results)
