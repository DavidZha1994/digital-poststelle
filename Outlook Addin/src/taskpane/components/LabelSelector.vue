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
  <div class="label-selector">
    <div class="label-section">
      <h3>Hauptkategorie</h3>
      <div class="label-grid">
        <button
          v-for="label in sortedMajorLabels"
          :key="label.label"
          :class="['label-button', { selected: selectedMajor === label.label }]"
          :style="getLabelStyle(label.score, label.label)"
          @click="selectMajorLabel(label.label)"
          :title="label.label"
        >
          {{ label.label }}
        </button>
      </div>
    </div>

    <div class="label-section">
      <h3>Unterkategorie</h3>
      <div v-if="hasMinorLabels" class="label-grid">
        <button
          v-for="label in sortedMinorLabels"
          :key="label.original_label"
          :class="['label-button', { selected: selectedMinor === label.original_label }]"
          :style="getLabelStyle(label.score, label.original_label)"
          @click="selectMinorLabel(label.original_label)"
          :title="label.original_label"
        >
          {{ label.original_label }}
        </button>
      </div>
      <div v-else class="no-minor-labels">
        Keine Unterkategorien verfügbar
      </div>
    </div>
  </div>
</template>

<script>
export default {
  name: 'LabelSelector',
  props: {
    labels: {
      type: Object,
      required: true
    },
    selectedProject: {
      type: Object,
      default: null
    }
  },
  data() {
    return {
      selectedMajor: null,
      selectedMinor: null,
      outputJson: {
        DOKTYP: '',
        KSTNUMMER: '',
        KSTZAEHLER: '',
        KSTNAME: ''
      }
    }
  },
  computed: {
    sortedMajorLabels() {
      return [...(this.labels.major_labels || [])].sort((a, b) => b.score - a.score);
    },
    hasMinorLabels() {
      return this.selectedMajor && 
             this.labels?.minor_labels?.[this.selectedMajor]?.length > 0;
    },
    sortedMinorLabels() {
      if (!this.hasMinorLabels) return [];
      return [...this.labels.minor_labels[this.selectedMajor]].sort((a, b) => b.score - a.score);
    }
  },
  watch: {
    selectedProject: {
      handler(newProject) {
        this.updateProjectInfo(newProject);
      },
      immediate: true
    },
    'labels': {
      immediate: true,
      handler(newLabels) {
        if (newLabels?.major_labels?.length) {
          const highestMajor = this.sortedMajorLabels[0];
          if (highestMajor) {
            this.selectMajorLabel(highestMajor.label);
          }
        }
      }
    },
    'selectedMajor': {
      immediate: true,
      handler(newMajor) {
        if (this.hasMinorLabels) {
          const highestMinor = this.sortedMinorLabels[0];
          if (highestMinor) {
            this.selectMinorLabel(highestMinor.original_label);
          }
        } else {
          this.selectedMinor = null;
          this.outputJson = {
            ...this.outputJson,
            DOKTYP: newMajor
          };
          this.$emit('json-updated', this.outputJson);
        }
      }
    }
  },
  methods: {
    getLabelStyle(score, label) {
      const isRemovedLabel = typeof label === 'string' && label.includes('(nicht mehr verfügbar)');

      const isUntrained = score === -10.0;
      
      if (isRemovedLabel) {
        return {
          borderLeftColor: '#e53935', 
          color: '#e53935',
          fontStyle: 'italic',
          position: 'relative',
          paddingLeft: '1.25rem'
        };
      }
      
      if (isUntrained) {
        return {
          borderLeftColor: '#ff9800',
          color: '#ff9800',
          backgroundColor: 'rgba(255, 152, 0, 0.08)', 
          borderStyle: 'dashed',
          borderWidth: '1px',
          fontWeight: '500',
          position: 'relative',
          paddingLeft: '1.25rem'
        };
      }
      
      const normalizedScore = this.normalizeScore(score);
      const hue = 210; 
      const saturation = 80;
      const lightness = 85 - (normalizedScore * 30);

      return {
        borderLeftColor: `hsl(${hue}, ${saturation}%, ${lightness}%)`,
      };
    },
    normalizeScore(score) {
      const minScore = -3;
      const maxScore = 3;
      return (score - minScore) / (maxScore - minScore);
    },
    selectMajorLabel(label) {
      this.selectedMajor = label;
      this.outputJson = {
        ...this.outputJson,
        DOKTYP: label
      };
      this.$emit('major-selected', label);
      this.$emit('json-updated', this.outputJson);
    },
    selectMinorLabel(label) {
      this.selectedMinor = label;
      this.outputJson = {
        ...this.outputJson,
        DOKTYP: label
      };
      this.$emit('minor-selected', label);
      this.$emit('json-updated', this.outputJson);
    },
    updateProjectInfo(project) {
      if (project) {
        this.outputJson = {
          ...this.outputJson,
          KSTNUMMER: project.KSTNUMMER || '',
          KSTZAEHLER: project.KSTZAEHLER || '',
          KSTNAME: project.display_name || ''
        };
        this.$emit('json-updated', this.outputJson);
      }
    }
  }
}
</script>

<style scoped>
.label-selector {
  padding: 10px;
  height: auto;
  min-height: 200px;
  max-height: 300px;
  overflow-y: auto;
  contain: content;
}

.label-section {
  margin-bottom: 15px;
}

.label-section h3 {
  font-size: 0.75rem;
  color: #1e88e5;
  margin-bottom: 0.375rem;
  font-weight: 500;
}

.label-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 8px;
  min-height: 40px;
}

.label-button {
  padding: 0.375rem 0.5rem;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  font-size: 0.75rem;
  text-align: left;
  cursor: pointer;
  transition: all 0.2s ease;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  height: 1.75rem;
  line-height: 1;
  color: #333;
  position: relative;
}

.label-button.selected {
  background: #1e88e5 !important;
  color: white;
  border-color: #1565c0;
  font-weight: 500;
  box-shadow: 0 2px 6px rgba(30, 136, 229, 0.3);
  padding-left: 1.25rem;
}

.label-button.selected::before {
  content: "✓";
  position: absolute;
  left: 0.375rem;
  top: 50%;
  transform: translateY(-50%);
  font-size: 0.75rem;
  color: white;
}

[style*="border-style: dashed"]::before {
  content: "★";
  position: absolute;
  left: 0.375rem;
  top: 50%;
  transform: translateY(-50%);
  font-size: 0.75rem;
  color: #ff9800;
}

[style*="font-style: italic"]::before {
  content: "❗";
  position: absolute;
  left: 0.375rem;
  top: 50%;
  transform: translateY(-50%);
  font-size: 0.75rem;
  color: #e53935;
}

.label-button:hover {
  background: rgba(30, 136, 229, 0.1);
  border-color: #1e88e5;
}

.label-button {
  border-left-width: 3px;
  transition: all 0.2s ease, border-left-color 0.2s ease;
}

.no-minor-labels {
  padding: 8px 12px;
  background-color: #f5f5f5;
  border-radius: 4px;
  color: #666;
  font-size: 12px;
  text-align: center;
  min-height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>