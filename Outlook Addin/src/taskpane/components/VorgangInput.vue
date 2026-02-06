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
  <div class="vorgang-input">
    <h6 class="vorgang-title">Vorgang</h6>
    <div class="input-container">
      <input 
        type="text" 
        v-model="inputValue"
        placeholder="Vorgang eingeben und Enter drücken"
        class="vorgang-input-field"
        @keyup.enter="addVorgang"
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
    
    <div class="vorgang-tags" v-if="vorgangList.length">
      <div 
        v-for="(vorgang, index) in vorgangList" 
        :key="index"
        class="vorgang-tag"
      >
        <span class="vorgang-text">{{ vorgang }}</span>
        <button 
          class="remove-tag"
          @click="removeVorgang(index)"
        >×</button>
      </div>
    </div>
  </div>
</template>

<script>
export default {
  name: 'VorgangInput',
  props: {
    vorgangData: {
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
      vorgangList: [],
      showSuggestions: false
    }
  },
  computed: {
    filteredSuggestions() {
      if (!this.showSuggestions) return [];
      const query = this.inputValue ? this.inputValue.toLowerCase() : '';
      
      return this.vorgangData
        .filter(suggestion => 
          suggestion.Vorgang && 
          (!this.selectedProject || String(suggestion.PROJEKT_Zaehler) === String(this.selectedProject?.KSTZAEHLER)) &&
          (this.inputValue === '' || suggestion.Vorgang.toLowerCase().includes(query)) &&
          !this.vorgangList.includes(suggestion.Vorgang)
        )
        .map(suggestion => suggestion.Vorgang);
    }
  },
  methods: {
    addVorgang() {
      if (this.inputValue.trim()) {
        this.vorgangList.push(this.inputValue.trim());
        this.inputValue = '';
        this.emitUpdate();
      }
    },
    removeVorgang(index) {
      this.vorgangList.splice(index, 1);
      this.emitUpdate();
    },
    emitUpdate() {
      this.$emit('vorgang-updated', this.vorgangList);
    },
    selectSuggestion(suggestion) {
      this.vorgangList.push(suggestion);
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
      if (document.activeElement === this.$el.querySelector('.vorgang-input-field')) {
        this.showSuggestions = true;
      }
    }
  }
}
</script>

<style scoped>
.vorgang-input {
  padding: 0.5rem;
}

.vorgang-title {
  font-size: 0.75rem;
  color: #1e88e5;
  margin-bottom: 0.375rem;
  font-weight: 500;
}

.input-container {
  margin-bottom: 0.5rem;
  position: relative;
}

.vorgang-input-field {
  width: 100%;
  padding: 0.375rem 0.5rem;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  font-size: 0.75rem;
  transition: border-color 0.2s ease;
}

.vorgang-input-field:focus {
  border-color: #1e88e5;
  outline: none;
}

.vorgang-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.vorgang-tag {
  display: inline-flex;
  align-items: center;
  background: #e3f2fd;
  border-radius: 4px;
  padding: 0.25rem 0.5rem;
  font-size: 0.75rem;
  color: #1565c0;
  max-width: 100%;
}

.vorgang-text {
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