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

import os
import yaml
from pathlib import Path

class ConfigManager:
    def __init__(self, env='dev'):
        self.env = env
        self.config = {}
        self._load_config()

    def _load_config(self):
        config_path = Path(__file__).parent / 'config.yaml'
        with open(config_path, 'r', encoding='utf-8') as f:
            all_config = yaml.safe_load(f)
            if self.env not in all_config:
                raise ValueError(f"Environment '{self.env}' not found in config.yaml")
            self.config = all_config[self.env]
            print(f"Loaded configuration for environment: {self.env}")

    def get(self, *keys):
        current = self.config
        for key in keys:
            if key not in current:
                return None
            current = current[key]
        return current

config = None

def set_environment(env):
    global config
    if env not in ['dev', 'prod']:
        raise ValueError("Environment must be either 'dev' or 'prod'")
    config = ConfigManager(env)
    print(f"Environment set to: {env}")
    base_url = config.get('jaeger_cloud', 'base_url')
    print(f"Using base URL: {base_url}")

set_environment('dev')