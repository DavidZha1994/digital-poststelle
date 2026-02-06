import os
import pandas as pd
import json
from tqdm import tqdm


df = pd.read_csv('Dataset/JaegerCloud_Data/data_20230905.csv', dtype=str, sep='\t', encoding='utf-8')
#json_df = json_df[json_df['INAKTIV'] == False]
# Load CSV files
csv_files = [os.path.join(root, file) for root, dirs, files in os.walk('../emails') for file in files if file.endswith('emails.csv')]

# Initialize variables
matching_data = []

# Iterate through CSV files
for file_path in tqdm(csv_files, desc='Processing csv files'):
    csv_df = pd.read_csv(file_path)
    
    # Convert 'Message-ID' column to strings
    csv_df['Message-ID'] = csv_df['Message-ID'].astype(str)


    # Perform string replacements
    csv_df['Message-ID'] = csv_df['Message-ID'].str.replace('\r\n\t', '', regex=False)
    csv_df['Message-ID'] = csv_df['Message-ID'].str.replace('??', '', regex=False)
    
    # Merge CSV and JSON data based on Message-ID and INTERNET_MESSAGE_ID
    merged_df = pd.merge(csv_df, df, how='inner', left_on='Message-ID', right_on='INTERNET_MESSAGE_ID')
    
    if not merged_df.empty:
        matching_data.append(merged_df)

# Concatenate all matching dataframes
if matching_data:
    final_matching_df = pd.concat(matching_data, ignore_index=True)
    
    # Save the final matching data to a new CSV file
    final_matching_df.to_csv('new_file.csv', index=False)
    num_matches = len(final_matching_df)
    print(f"Matching data saved to 'new_file.csv'")
    print(f"Total matches found: {num_matches}")
else:
    print("No matching data found.")

print(f"Total entries in JSON: {len(df)}")
print(f"Total entries in CSV files: {sum(len(pd.read_csv(file)) for file in csv_files)}")
