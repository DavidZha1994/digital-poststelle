import os
import pandas as pd
import csv
from tqdm import tqdm
import clean_msg_config


def merge_csv_files(directory_path, file_prefix, output_filename, merged_no_dup_filename):
    csv_files = [f for f in os.listdir(directory_path) if os.path.isfile(os.path.join(directory_path, f)) and f.endswith('.csv') and f.startswith(file_prefix)]
    
    all_data = []
    for csv_file in tqdm(csv_files, desc='Reading CSV files'):
        file_path = os.path.join(directory_path, csv_file)
        df = pd.read_csv(file_path, delimiter='\t', quotechar='\'', quoting=csv.QUOTE_ALL, encoding='utf-8-sig', dtype=str)      
        all_data.append(df)

    merged_data = pd.concat(all_data, axis=0, ignore_index=True)
    words = ['Adressen', 'Kostenstellen', 'Personalliste']
    if all(word not in directory_path for word in words):
        merged_data.dropna(subset=['Message-ID'], inplace=True)
        values_DOKTYPEBENE1_num = merged_data['values_DOKTYPEBENE1'].str.extract(r'(\d+)')
        merged_data['values_DOKTYPEBENE2'] = merged_data.apply(
            lambda row: f"{values_DOKTYPEBENE1_num.loc[row.name][0]}-XX kein Wert" if pd.isna(row['values_DOKTYPEBENE2']) else row['values_DOKTYPEBENE2'],
            axis=1
        )

    df_no_duplicates = merged_data.drop_duplicates(subset=["revisionId"])

    output_path = os.path.join(directory_path, output_filename)
    merged_data.to_csv(output_path, index=False, quoting=csv.QUOTE_ALL, encoding='utf-8')
    output_path_no_dup = os.path.join(directory_path, merged_no_dup_filename)
    df_no_duplicates.to_csv(output_path_no_dup, index=False, quoting=csv.QUOTE_ALL, encoding='utf-8')
    print(f"Files have been successfully merged and saved as {output_path_no_dup}")

    if all(word not in directory_path for word in words):
        pattern = r'^\d{2}-XX kein Wert$|^\d{2}-\d{2} .*'
        filtered_df, non_filtered_df = filter_dataframe_by_pattern(df_no_duplicates, 'values_DOKTYPEBENE2', pattern)

        filtered_df.to_csv(os.path.join(clean_msg_config.DIRECTORY_PATH, clean_msg_config.FINAL_CLEANED_FILENAME), quoting=csv.QUOTE_ALL, encoding='utf-8', index=False)
        print(f"Files have been cleaned and saved as {clean_msg_config.FINAL_CLEANED_FILENAME}")

        return filtered_df
    return df_no_duplicates

def filter_dataframe_by_pattern(df, column_name, pattern):
    mask = df[column_name].notna() & df[column_name].str.match(pattern, na=False)
    filtered_df = df[mask]
    non_filtered_df = df[~mask]
    filtered_df.reset_index(drop=True, inplace=True)
    non_filtered_df.reset_index(drop=True, inplace=True)

    return filtered_df, non_filtered_df

def add_attachments_to_df(df, attachments_folder, add_attachments):
    if add_attachments:
        attachments_dict = {}
        for message_id in os.listdir(attachments_folder):
            folder_path = os.path.join(attachments_folder, message_id)
            if os.path.isdir(folder_path):
                attachments_dict[message_id] = ', '.join(os.listdir(folder_path))

        attachments_series = df['Message-ID'].apply(lambda x: attachments_dict.get(x, ''))

        df = pd.concat([df, attachments_series.rename('attachments')], axis=1)

    return df


if __name__ == "__main__":
    filtered_df = merge_csv_files(clean_msg_config.DIRECTORY_PATH, clean_msg_config.RAW_CSV_PREFIX, clean_msg_config.RAW_MERGED_FILENAME, clean_msg_config.PROCESSED_MERGED_NO_DUP_FILENAME)
    

    if clean_msg_config.ADD_ATTACHMENTS:
        updated_df = add_attachments_to_df(filtered_df, clean_msg_config.ATTACHMENTS_FOLDER, clean_msg_config.ADD_ATTACHMENTS)
        updated_df.to_csv(os.path.join(clean_msg_config.DIRECTORY_PATH, clean_msg_config.FINAL_CLEANED_WITH_ATTACHMENTS_FILENAME), quoting=csv.QUOTE_ALL, encoding='utf-8', index=False)
        print(f"Files have been cleaned and saved as {clean_msg_config.FINAL_CLEANED_WITH_ATTACHMENTS_FILENAME}")

