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

import pandas as pd
from sklearn.model_selection import train_test_split
from collections import Counter
import os
import json
import numpy as np
from concurrent.futures import ThreadPoolExecutor
import re
import csv
import multiprocessing
from tqdm import tqdm
import concurrent.futures

from pathlib import Path

import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm


progress_count = multiprocessing.Value('i', 0)


def update_progress_bar(total):
    with progress_count.get_lock():
        progress_count.value += 1
        pbar.update(1)

def get_attachments(message_id, attachments_folder_path):
    message_attachments_path = Path(attachments_folder_path) / message_id
    if message_attachments_path.exists():
        filename_list = [f for f in message_attachments_path.iterdir() if f.is_file() and f.name not in {'.DS_Store', 'Thumbs.db'}]
        return filename_list
    return []


def clean_and_mark_emails(email_body, max_layers=None):

    excessive_whitespace_and_newlines_pattern = re.compile(r'(\n|\r\n)[ \t]*(\n|\r\n)+')

    email_middle_clean_pattern = re.compile(
    r"\[Externe E-Mail\] Diese E-Mail kommt von einer externen E-Mail-Adresse\. Bitte klicken Sie nicht auf Links oder Anhänge, solange Sie nicht von der Echtheit der Nachricht überzeugt sind\.",
    re.DOTALL | re.IGNORECASE)
    email_end_clean_pattern = re.compile(
        r"(mit freundlichen grüßen|viele grüße|vielen dank|mit freundlichem gruß|beste grüße|freundliche grüße|kind regards|best regards|sincerely|cordially|warm regards).*?(?=(Von:|From:).*?(Gesendet:|Sent:).*?(\n|\r\n?)(An:|To:).*?(\n|\r\n?)|$)",
        re.IGNORECASE | re.DOTALL)
    link_clean_pattern = re.compile(
        r"https?://[^\s]+|www\.[^\s]+",
        re.IGNORECASE)

    email_pattern = re.compile(r"(Von:|From:).+?(?=(Von:|From:)|\Z)", re.IGNORECASE | re.DOTALL | re.MULTILINE| re.VERBOSE)

    layer = 0
    marked_emails = []

    for match in email_pattern.finditer(email_body):

        if max_layers is not None and layer >= max_layers:
            break
        segment = match.group().strip()
        
        # 应用清理步骤
        segment = excessive_whitespace_and_newlines_pattern.sub('\n', segment)
        segment = email_middle_clean_pattern.sub('', segment)
        segment = email_end_clean_pattern.sub('', segment)
        segment = link_clean_pattern.sub('', segment)
        marked_emails.append(segment)
        layer += 1


    return marked_emails



def extract_domains(email_address):
    # Regular expression to match domain names in an email address
    domain_pattern = re.compile(r'@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,6})')
    domain_matches = domain_pattern.findall(email_address)
    return domain_matches


def process_chunk(chunk, attachment_data, attachments_folder_path, include_attachments, max_layers=None, split_layers=True, use_domains=False):
    processed_data = []
    for index, row in chunk.iterrows():
        message_id = str(row['Message-ID'])
        label = str(row['values_DOKTYPEBENE2'])
        subject_str = str(row['Subject']).replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        body_str = str(row['Body']).replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        attachments_info = ''

        if include_attachments:
                attachments = get_attachments(message_id, attachments_folder_path)
                if len(attachments) > 0:
                    attachments_info = '; Anhänge:'

                    for attachment_path in attachments:
                        filtered_data = attachment_data[attachment_data['File Path'] == str(attachment_path)]

                        if not filtered_data.empty:
                            processed_text = filtered_data['Processed Text'].iloc[0]
                        else:

                            processed_text = "No processed text found for this file path"

                        if include_attachments_info:
                            attachments_info += f'{attachment_path.name}: {processed_text};'
                        else:
                            attachments_info += f'{attachment_path.name};'
        if use_domains:
            from_domains = extract_domains(str(row['From']))
            from_domains_str = ', '.join(from_domains)

            to_domains = extract_domains(str(row['To']))
            to_domains_str = ', '.join(to_domains)

            cc_domains_str = ''
            if row['CC'] != '':
                cc_domains = extract_domains(str(row['CC']))
                cc_domains_str = '; CC: ' + ', '.join(cc_domains)

            full_text = (
                f'Von: {from_domains_str}'
                f'{("; An: " + to_domains_str) if to_domains_str else ""}'
                f'{cc_domains_str}'
                f'{("; Betreff: " + subject_str) if subject_str else ""}'
                f'{("; " + body_str) if body_str else ""}'
            )

        else:
            from_str = str(row['From'])
            to_str = str(row['To'])
            cc_str = ''
            if pd.notna(row['CC']) and row['CC'] != '':
                cc_str = '; CC: ' + str(row['CC'])

            full_text = (
                f'Von: {from_str}'
                f'{("; An: " + to_str) if to_str else ""}'
                f'{cc_str}'
                f'{("; Betreff: " + subject_str) if subject_str else ""}'
                f'{("; " + body_str) if body_str else ""}'
            )

        cleaned_layers = clean_and_mark_emails(full_text, max_layers)

        if split_layers:
            for layer in cleaned_layers:
                layer = layer + attachments_info
                processed_data.append((message_id, label, layer))
        else:
            combined_layers = '; '.join(cleaned_layers) + attachments_info          
            processed_data.append((message_id, label, combined_layers))
        
        update_progress_bar(len(chunk))

    return pd.DataFrame(processed_data, columns=['Message-ID', 'label', 'text'])



def preprocess_data(data, attachment_data, output_directory, attachments_folder_path, include_attachments, min_samples_per_label=100, max_layers=None, split_layers=True, use_domains=False, use_stratified_sampling=True):
    num_workers = os.cpu_count()

    chunks = np.array_split(data, num_workers)
    processed_chunks = []

    with ThreadPoolExecutor(max_workers=num_workers) as executor:
        tasks = [executor.submit(process_chunk, chunk, attachment_data, attachments_folder_path, include_attachments, max_layers, split_layers, use_domains) for chunk in chunks]

        for task in concurrent.futures.as_completed(tasks):
            processed_chunks.append(task.result())


    data = pd.concat(processed_chunks)

    # Continue processing with the full_text feature
    X = data['text'].values
    y = data['label'].values
    message_ids = data['Message-ID'].values

    # Use Counter to count the number of samples for each label
    label_counts = Counter(y)
    # Find labels with sample counts greater than or equal to min_samples_per_label
    selected_labels = [label for label, count in label_counts.items() if count >= min_samples_per_label]

    # Filter samples that meet the criteria
    selected_indices = [i for i, label in enumerate(y) if label in selected_labels]
    X = X[selected_indices]
    y = y[selected_indices]
    message_ids = message_ids[selected_indices]

    if use_stratified_sampling:
        # Calculate the average number of samples for labels that meet the criteria
        label_avg_samples = int(np.mean([label_counts[label] for label in selected_labels]))

        # Build a dictionary to adjust the number of samples for each label to the average
        label_samples_adjusted = {}
        for label in selected_labels:
            label_samples_adjusted[label] = X[y == label][:label_avg_samples]

        # Reassemble the data from the dictionary into X_resampled and y_resampled
        X_resampled = []
        y_resampled = []
        message_ids_resampled = []
        for label, samples in label_samples_adjusted.items():
            X_resampled.extend(samples)
            y_resampled.extend([label] * len(samples))
            message_ids_resampled.extend(message_ids[y == label][:label_avg_samples])

        X_resampled = np.array(X_resampled)
        y_resampled = np.array(y_resampled)
        message_ids_resampled = np.array(message_ids_resampled)

        # Split the dataset using Stratified Sampling
        X_train, X_temp, y_train, y_temp, message_ids_train, message_ids_temp = train_test_split(
            X_resampled, y_resampled, message_ids_resampled, test_size=0.2, random_state=42, stratify=y_resampled
        )
        X_val, X_test, y_val, y_test, message_ids_val, message_ids_test = train_test_split(
            X_temp, y_temp, message_ids_temp, test_size=0.25, random_state=42, stratify=y_temp
        )
    else:
        # Simple random split without stratified sampling
        X_train, X_temp, y_train, y_temp, message_ids_train, message_ids_temp = train_test_split(
            X, y, message_ids, test_size=0.2, random_state=42
        )
        X_val, X_test, y_val, y_test, message_ids_val, message_ids_test = train_test_split(
            X_temp, y_temp, message_ids_temp, test_size=0.25, random_state=42
        )

    # Check and create directories


    # Create DataFrames for train, val, and test data
    train_data = pd.DataFrame({'Message-ID': message_ids_train, 'text': X_train, 'label': y_train})
    val_data = pd.DataFrame({'Message-ID': message_ids_val, 'text': X_val, 'label': y_val})
    test_data = pd.DataFrame({'Message-ID': message_ids_test, 'text': X_test, 'label': y_test})

    output_directory.mkdir(parents=True, exist_ok=True)

    # Save the processed data to CSV files
    train_data.to_csv( Path(output_directory/'train_data.csv'), index=False, quoting=csv.QUOTE_ALL, encoding='utf-8')
    val_data.to_csv(Path(output_directory/'val_data.csv'), index=False, quoting=csv.QUOTE_ALL, encoding='utf-8')
    test_data.to_csv(Path(output_directory/'test_data.csv'), index=False, quoting=csv.QUOTE_ALL, encoding='utf-8')



if __name__ == "__main__":
    use_stratified_sampling = True
    max_layers = None 
    min_samples_per_label = 100
    use_domains = False
    split_layers = False
    include_attachments = True
    include_attachments_info = True
    
    csv_file = Path('Dataset/JaegerCloud_Data_2024/msg/combined_data/final_cleaned_msg.csv')
    attachment_csv_file = Path('Dataset/JaegerCloud_Data_2024/processed_texts_filtered.csv')
    attachments_folder_path = Path('Dataset/JaegerCloud_Data_2024/attachments')
    
    stratify_part = 'strat' if use_stratified_sampling else 'no_strat'
    layer_part = 'all' if max_layers is None else f'last{max_layers}'
    split_part = 'split' if split_layers else 'comb'
    domain_part = 'dom' if use_domains else 'no_dom'
    attach_part = 'att' if include_attachments else 'no_att'
    info_part = 'info' if include_attachments_info else 'no_info'
    
    output_directory = Path(f'Dataset/JaegerCloud_Data_2024/Data/{stratify_part}_{layer_part}_{split_part}_{domain_part}_{attach_part}_{info_part}/')

    data = pd.read_csv(csv_file, quoting=csv.QUOTE_ALL, encoding='utf-8', dtype=str)
    attachment_data = pd.read_csv(attachment_csv_file)
    with tqdm(total=len(data), desc="Processing Data") as pbar:
        progress_count.value = 0
        preprocess_data(data, attachment_data, output_directory, attachments_folder_path, include_attachments, min_samples_per_label, max_layers, split_layers, use_domains, use_stratified_sampling)

