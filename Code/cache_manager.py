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

import json
import os
import time
from pathlib import Path
from datetime import datetime

class CacheManager:
    def __init__(self, cache_dir="cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.projects_cache_file = self.cache_dir / "projects_cache.json"
        self.partners_cache_file = self.cache_dir / "partners_cache.json"
        self.vorgang_cache_file = self.cache_dir / "vorgang_cache.json"
        self.stichwort_cache_file = self.cache_dir / "stichwort_cache.json"

    def save_projects_cache(self, projects_data):
        with open(self.projects_cache_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': datetime.now().isoformat(),
                'data': projects_data
            }, f, ensure_ascii=False, indent=2)

    def save_partners_cache(self, partners_data):
        with open(self.partners_cache_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': datetime.now().isoformat(),
                'data': partners_data
            }, f, ensure_ascii=False, indent=2)

    def load_projects_cache(self):
        start_time = time.time()
        if not self.projects_cache_file.exists():
            return None, 0
        try:
            with open(self.projects_cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)['data']
                load_time = time.time() - start_time
                return data, load_time
        except Exception as e:
            print(f"Error loading projects cache: {e}")
            return None, 0

    def load_partners_cache(self):
        start_time = time.time()
        if not self.partners_cache_file.exists():
            return None, 0
        try:
            with open(self.partners_cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)['data']
                load_time = time.time() - start_time
                return data, load_time
        except Exception as e:
            print(f"Error loading partners cache: {e}")
            return None, 0

    def save_vorgang_cache(self, vorgang_data):
        with open(self.vorgang_cache_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': datetime.now().isoformat(),
                'data': vorgang_data
            }, f, ensure_ascii=False, indent=2)

    def save_stichwort_cache(self, stichwort_data):
        with open(self.stichwort_cache_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': datetime.now().isoformat(),
                'data': stichwort_data
            }, f, ensure_ascii=False, indent=2)

    def load_vorgang_cache(self):
        start_time = time.time()
        if not self.vorgang_cache_file.exists():
            return None, 0
        try:
            with open(self.vorgang_cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)['data']
                load_time = time.time() - start_time
                return data, load_time
        except Exception as e:
            print(f"Error loading vorgang cache: {e}")
            return None, 0

    def load_stichwort_cache(self):
        start_time = time.time()
        if not self.stichwort_cache_file.exists():
            return None, 0
        try:
            with open(self.stichwort_cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)['data']
                load_time = time.time() - start_time
                return data, load_time
        except Exception as e:
            print(f"Error loading stichwort cache: {e}")
            return None, 0

    def clear_cache(self):
        if self.projects_cache_file.exists():
            self.projects_cache_file.unlink()
        if self.partners_cache_file.exists():
            self.partners_cache_file.unlink()
        if self.vorgang_cache_file.exists():
            self.vorgang_cache_file.unlink()
        if self.stichwort_cache_file.exists():
            self.stichwort_cache_file.unlink()