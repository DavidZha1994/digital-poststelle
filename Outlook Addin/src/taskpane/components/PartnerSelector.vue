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
  <div class="partner-selector">
    <h6 class="partner-title">Geschäftspartner</h6>
    <div class="search-container">
      <input 
        type="text" 
        v-model="searchQuery"
        placeholder="Geschäftspartner suchen"
        class="search-input"
        @focus="isDropdownVisible = true"
        @blur="handleBlur"
      >
      
      <div 
        v-if="isDropdownVisible && getFilteredPartners.length" 
        class="dropdown-container"
      >
        <div 
          v-for="partner in getFilteredPartners" 
          :key="partner.GPZAEHLER"
          class="partner-item"
          :class="{ selected: isPartnerSelected(partner) }"
          @mousedown="selectPartner(partner)"
        >
          <div class="partner-grid">
            <div class="partner-column">
              <div class="column-label">Geschäftspartner</div>
              <div class="column-value">{{ partner.GPNAME1 }}</div>
            </div>
            <div class="partner-column">
              <div class="column-label">Person</div>
              <div class="column-value">{{ partner.PERSONANZEIGENAME || '' }}</div>
            </div>
            <div class="partner-column">
              <div class="column-label">Ort</div>
              <div class="column-value">{{ partner.GPORT || '' }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
    
    <div v-if="selectedPartner" class="selected-partner">
      <div class="partner-info">
        <span class="partner-name">{{ selectedPartner.GPNAME1 }}</span>
        <span class="partner-address">
          {{ [selectedPartner.GPORT, selectedPartner.GPPLZ, selectedPartner.GPStrasse].filter(Boolean).join(', ') }}
        </span>
      </div>
      <button class="clear-button" @click="clearSelection">×</button>
    </div>
  </div>
</template>

<script>
export default {
  name: 'PartnerSelector',
  props: {
    partners: {
      type: Array,
      required: true
    },
    selectedProjectNumber: {
      type: String,
      required: true
    }
  },
  data() {
    return {
      searchQuery: '',
      selectedPartner: null,
      isDropdownVisible: false,
      displayLimit: 5
    }
  },
  computed: {
    filteredPartners() {
      if (!this.partners) return [];
      
      const mappedPartners = this.partners.map(partner => ({
        GPNAME1: partner.gpname1 || '',
        GPNUMMER: partner.gpnummer || '',
        GPORT: partner.gport || '',
        GPPLZ: partner.gpplz || '',
        GPStrasse: partner.gpstrasse || '',
        GPZAEHLER: partner.gpzaehler || '',
        BETRIEBNUMMER: partner.betriebnummer || '',
        KSTNUMMER: partner.kstnummer || '',
        GPFILTER: partner.gpfilter || false,
        PERSONANZEIGENAME: partner.personanzeigename || ''
      }));

      return mappedPartners.filter(partner => {
        if (!this.selectedProjectNumber) return true;
        if (!partner.KSTNUMMER) return false;
        return partner.KSTNUMMER === this.selectedProjectNumber;
      });
    },
    getFilteredPartners() {
      if (!this.searchQuery) return this.filteredPartners;
      
      const query = this.searchQuery.toString().toLowerCase();
      const filtered = this.filteredPartners.filter(partner => {
        if (!partner) return false;
        return (
          (partner.GPNAME1 && partner.GPNAME1.toString().toLowerCase().includes(query)) ||
          (partner.PERSONANZEIGENAME && partner.PERSONANZEIGENAME.toString().toLowerCase().includes(query)) ||
          (partner.GPORT && partner.GPORT.toString().toLowerCase().includes(query)) ||
          (partner.GPPLZ && partner.GPPLZ.toString().toLowerCase().includes(query)) ||
          (partner.GPStrasse && partner.GPStrasse.toString().toLowerCase().includes(query))
        );
      });
      return filtered;
    },
  },
  methods: {
    showMoreResults() {
      this.displayLimit += 5;
    },
    isPartnerSelected(partner) {
      if (!partner || !this.selectedPartner) return false;
      return this.selectedPartner.GPZAEHLER === partner.GPZAEHLER;
    },
    selectPartner(partner) {
      if (!partner) return;
      this.selectedPartner = {
        GPFILTER: true,
        GPNAME1: partner.GPNAME1 || '',
        GPNUMMER: partner.GPNUMMER || '',
        GPORT: partner.GPORT || '',
        GPPLZ: partner.GPPLZ || '',
        GPStrasse: partner.GPStrasse || '',
        GPZAEHLER: partner.GPZAEHLER || '',
        BETRIEBNUMMER: partner.BETRIEBNUMMER || '',
        PERSONANZEIGENAME: partner.PERSONANZEIGENAME || ''
      };
      this.searchQuery = this.selectedPartner.GPNAME1;
      this.$emit('partner-selected', this.selectedPartner);
    },
    clearSelection() {
      this.selectedPartner = null;
      this.searchQuery = '';
      this.$emit('partner-selected', null);
    },
    handleBlur() {
      setTimeout(() => {
        this.isDropdownVisible = false;
      }, 200);
    }
  },
  watch: {
    selectedProjectNumber() {
      this.clearSelection();
    }
  }
}
</script>

<style scoped>
.partner-selector {
  padding: 0.5rem;
  position: relative;
  top: 0;
  transition: top 0.2s ease;
}

.partner-title {
  font-size: 0.75rem;
  color: #1e88e5;
  margin-bottom: 0.375rem;
  font-weight: 500;
}

.search-container {
  position: relative;
}

.search-input {
  width: 100%;
  padding: 0.375rem 0.5rem;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  font-size: 0.75rem;
  transition: border-color 0.2s ease;
}

.search-input:focus {
  border-color: #1e88e5;
  outline: none;
}

.dropdown-container {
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

.partner-grid {
  display: grid;
  grid-template-columns: 2fr 2fr 1fr;
  gap: 0.5rem;
  width: 100%;
}

.partner-column {
  overflow: hidden;
}

.column-label {
  font-size: 0.625rem;
  color: #666;
  margin-bottom: 0.125rem;
}

.column-value {
  font-size: 0.75rem;
  color: #2c3e50;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.partner-item {
  padding: 0.5rem;
  cursor: pointer;
  border-bottom: 1px solid #f5f5f5;
  transition: background-color 0.2s ease;
}

.partner-item:hover {
  background-color: #f5f5f5;
}

.partner-item.selected {
  background-color: #e3f2fd;
}

.partner-name {
  font-weight: 500;
  color: #1e88e5;
  font-size: 0.875rem;
}

.partner-details {
  color: #666;
  font-size: 0.75rem;
  margin-top: 0.125rem;
  display: flex;
  gap: 0.5rem;
}

.more-results {
  padding: 0.5rem;
  text-align: center;
  color: #666;
  font-size: 0.75rem;
  background: #f5f5f5;
  cursor: pointer;
}

.more-results-button {
  border: none;
  background: none;
  color: #1e88e5;
  cursor: pointer;
  font-size: 0.75rem;
  padding: 0;
}

.more-results-button:hover {
  text-decoration: underline;
}

.selected-partner {
  margin-top: 0.5rem;
  padding: 0.5rem;
  background: #e3f2fd;
  border-radius: 4px;
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
}

.partner-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.partner-address {
  color: #666;
  font-size: 0.75rem;
  margin-top: 0.125rem;
}

.clear-button {
  width: 1.25rem;
  height: 1.25rem;
  border: none;
  background: rgba(0,0,0,0.1);
  color: #666;
  border-radius: 50%;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  font-size: 0.875rem;
  line-height: 1;
  flex-shrink: 0;
}

.clear-button:hover {
  background: #d32f2f;
  color: white;
}
</style>