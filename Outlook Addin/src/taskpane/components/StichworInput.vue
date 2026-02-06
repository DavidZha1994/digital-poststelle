<!--
  Author: Yu Zha, Machine Learning Researcher at Jaeger Gruppe
  License: MIT

  Copyright (c) 2023 Jaeger Gruppe

  Permission is hereby granted, free of charge, to any person obtaining a copy
  of this software and associated documentation files (the "Software"), to deal
  in the Software without restriction, including without limitation the rights
  to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
  copies of the Software, and to permit persons to whom the Software is
  furnished to do so, subject to the following conditions:

  The above copyright notice and this permission notice shall be included in all
  copies or substantial portions of the Software.

  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
  SOFTWARE.
-->

<template>
  <div class="stichwor-input">
    <h6 class="stichwor-title">Stichwort</h6>
    <div class="input-container">
      <input 
        type="text" 
        v-model="inputValue"
        placeholder="Stichwort eingeben und Enter drücken"
        class="stichwor-input-field"
        @keyup.enter="addStichwor"
        @focus="showSuggestions = true"
        @blur="handleBlur"
      >

      <div 
        v-if="showSuggestions && filteredSuggestions.length" 
        class="suggestions-container"
      >
        <div 
          v-for="suggestion in filteredSuggestions" 
          :key="suggestion"
          class="suggestion-item"
          @mousedown="selectSuggestion(suggestion)"
        >
          {{ suggestion }}
        </div>
      </div>
    </div>
    
    <div class="stichwor-tags" v-if="stichworList.length">
      <div 
        v-for="(stichwor, index) in stichworList" 
        :key="index"
        class="stichwor-tag"
      >
        <span class="stichwor-text">{{ stichwor }}</span>
        <button 
          class="remove-tag"
          @click="removeStichwor(index)"
        >×</button>
      </div>
    </div>
  </div>
</template>

<script>
export default {
  name: 'StichworInput',
  props: {
    stichworData: {
      type: Array,
      default: () => []
    },
    selectedProject: {
      type: Object,
      default: null
    }
  },
  data() {
    return {
      inputValue: '',
      stichworList: [],
      showSuggestions: false
    }
  },
  computed: {
    filteredSuggestions() {
      if (!this.showSuggestions) return [];
      const query = this.inputValue ? this.inputValue.toLowerCase() : '';
      
      return this.stichworData
        .filter(suggestion => 
          suggestion.Stichwort && 
          (!this.selectedProject || String(suggestion.PROJEKT_Zaehler) === String(this.selectedProject?.KSTZAEHLER)) &&
          (this.inputValue === '' || suggestion.Stichwort.toLowerCase().includes(query)) &&
          !this.stichworList.includes(suggestion.Stichwort)
        )
        .map(suggestion => suggestion.Stichwort);
    }
  },
  methods: {
    addStichwor() {
      if (this.inputValue.trim()) {
        this.stichworList.push(this.inputValue.trim());
        this.inputValue = '';
        this.emitUpdate();
      }
    },
    removeStichwor(index) {
      this.stichworList.splice(index, 1);
      this.emitUpdate();
    },
    emitUpdate() {
      this.$emit('stichwor-updated', this.stichworList);
    },
    selectSuggestion(suggestion) {
      this.stichworList.push(suggestion);
      this.inputValue = '';
      this.emitUpdate();
    },
    handleBlur() {
      setTimeout(() => {
        this.showSuggestions = false;
      }, 200);
    }
  },
  watch: {
    selectedProject() {
      // 当项目变更时，如果输入框有焦点，重新显示过滤后的建议
      if (document.activeElement === this.$el.querySelector('.stichwor-input-field')) {
        this.showSuggestions = true;
      }
    }
  }
}
</script>

<style scoped>
.stichwor-input {
  padding: 0.5rem;
}

.stichwor-title {
  font-size: 0.75rem;
  color: #1e88e5;
  margin-bottom: 0.375rem;
  font-weight: 500;
}

.input-container {
  margin-bottom: 0.5rem;
  position: relative;
}

.stichwor-input-field {
  width: 100%;
  padding: 0.375rem 0.5rem;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  font-size: 0.75rem;
  transition: border-color 0.2s ease;
}

.stichwor-input-field:focus {
  border-color: #1e88e5;
  outline: none;
}

.stichwor-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.stichwor-tag {
  display: inline-flex;
  align-items: center;
  background: #e3f2fd;
  border-radius: 4px;
  padding: 0.25rem 0.5rem;
  font-size: 0.75rem;
  color: #1565c0;
  max-width: 100%;
}

.stichwor-text {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.remove-tag {
  width: 1rem;
  height: 1rem;
  border: none;
  background: rgba(0,0,0,0.1);
  color: #666;
  border-radius: 50%;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  font-size: 0.75rem;
  line-height: 1;
  margin-left: 0.25rem;
}

.remove-tag:hover {
  background: #d32f2f;
  color: white;
}

.suggestions-container {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  max-height: 15rem;
  overflow-y: auto;
  background: white;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  z-index: 1000;
  margin-top: 0.25rem;
}

.suggestion-item {
  padding: 0.5rem;
  cursor: pointer;
  border-bottom: 1px solid #f5f5f5;
  transition: background-color 0.2s ease;
  font-size: 0.75rem;
}

.suggestion-item:hover {
  background-color: #f5f5f5;
}
</style>