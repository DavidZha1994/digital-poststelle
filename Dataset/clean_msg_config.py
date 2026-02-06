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
# Base directory
BASE_DIRECTORY = "./Dataset/JaegerCloud_Data_2024"

# Subdirectories
MSG_SUBDIR = "msg/combined_data"
ATTACHMENTS_SUBDIR = "attachments"

# Full Paths
DIRECTORY_PATH = f"{BASE_DIRECTORY}/{MSG_SUBDIR}"
ATTACHMENTS_FOLDER = f"{BASE_DIRECTORY}/{ATTACHMENTS_SUBDIR}"


# Filenames and prefixes
RAW_CSV_PREFIX = 'temp_csv_'
RAW_MERGED_FILENAME = 'raw_merged_msg.csv'
PROCESSED_MERGED_NO_DUP_FILENAME = 'processed_merged_no_duplicates.csv'
FINAL_CLEANED_FILENAME = 'final_cleaned_msg.csv'
FINAL_CLEANED_WITH_ATTACHMENTS_FILENAME = 'final_cleaned_with_attachments.csv'


# Other configurations
ADD_ATTACHMENTS = False


