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
  <div class="project-selector">
    <div v-for="(projectList, email) in sortedProjectsData" :key="email" class="email-section">
      <h6 class="email-title">{{ formatEmailDisplay(email) }}</h6>
      <div class="search-container">
        <input 
          type="text" 
          v-model="searchQueries[email]"
          :placeholder="'Projektnummer oder -name eingeben'"
          class="search-input"
          @focus="focusedEmail = email"
          @blur="handleBlur"
        >
        
        <div 
          v-if="focusedEmail === email && getFilteredProjects(email).length" 
          class="dropdown-container"
          ref="dropdown"
        >
          <div 
            v-for="project in getFilteredProjects(email).slice(0, 5)" 
            :key="project.KSTNUMMER"
            class="project-item"
            :class="{ selected: isProjectSelected(project, email) }"
            @mousedown="selectProject(project, email)"
          >
            <div class="project-number">{{ project.KSTNUMMER }}</div>
            <div class="project-name">{{ project.display_name }}</div>
          </div>
          <div v-if="getFilteredProjects(email).length > 5" class="more-results">
            {{ getFilteredProjects(email).length - 5 }} weitere Ergebnisse...
          </div>
        </div>
      </div>
      
      <div v-if="selectedProjects[email]" class="selected-project">
        <div class="project-info">
          <span class="project-number">{{ selectedProjects[email].KSTNUMMER }}</span>
          <span class="project-name">{{ selectedProjects[email].display_name }}</span>
        </div>
        <button class="clear-button" @click="clearSelection(email)">×</button>
      </div>
    </div>
  </div>
</template>

<script>
export default {
  name: 'ProjectSelector',
  props: {
    projectsData: {
      type: Object,
      required: true
    },
    emailSubject: {
      type: String,
      default: ''
    }
  },
  data() {
    return {
      searchQueries: {},
      selectedProjects: {},
      focusedEmail: null
    }
  },
  computed: {
    sortedProjectsData() {
      if (!this.projectsData) return {};
      
      const entries = Object.entries(this.projectsData);
      return Object.fromEntries(
        entries.sort(([a], [b]) => {
          if (a.toLowerCase() === 'alle') return 1;
          if (b.toLowerCase() === 'alle') return -1;
          return a.localeCompare(b);
        })
      );
    }
  },
  mounted() {
    this.autoMatchProjects();
  },
  methods: {
    autoMatchProjects() {
      if (!this.emailSubject) return;

      const patterns = [
        /\b\d{5,7}\b/g,
      ];
      
      let allNumbers = [];
      patterns.forEach(pattern => {
        const matches = this.emailSubject.match(pattern) || [];
        allNumbers = [...allNumbers, ...matches];
      });
      
      if (!allNumbers.length) return;
      

      Object.entries(this.projectsData).forEach(([email, projects]) => {

        for (const number of allNumbers) {

          const normalizedNumber = number.replace(/-/g, '');
          

          const matchedProject = projects.find(project => {
            const projectNumber = project.KSTNUMMER.replace(/\D/g, '');

            return projectNumber === normalizedNumber ||
                   projectNumber.includes(normalizedNumber) ||
                   normalizedNumber.includes(projectNumber);
          });
          

          if (matchedProject) {
            this.selectProject(matchedProject, email);
            break;
          }
        }
      });
    },
    formatEmailDisplay(email) {
      if (email.toLowerCase() === 'alle') {
        return 'Alle Projekte';
      }
      return `Projekte für ${email}`;
    },
    getFilteredProjects(email) {
      const query = (this.searchQueries[email] || '').toLowerCase();
      const projects = this.projectsData[email] || [];
      
      if (!query) return projects;
      
      return projects.filter(project => 
        project.KSTNUMMER.toLowerCase().includes(query) ||
        project.display_name.toLowerCase().includes(query)
      );
    },
    isProjectSelected(project, email) {
      return this.selectedProjects[email]?.KSTNUMMER === project.KSTNUMMER;
    },
    selectProject(project, email) {
      this.selectedProjects[email] = project;
      this.searchQueries[email] = project.KSTNUMMER;
      this.$emit('project-selected', {
        project,
        email,
        projectInfo: {
          KSTNUMMER: project.KSTNUMMER || '',
          KSTZAEHLER: project.KSTZAEHLER || '',
          KSTNAME: project.display_name || ''
        }
      });
    },
    clearSelection(email) {
      this.selectedProjects[email] = null;
      this.searchQueries[email] = '';
    },
    handleBlur() {
      setTimeout(() => {
        this.focusedEmail = null;
      }, 200);
    }
  }
}
</script>

<style scoped>
.project-selector {
  padding: 0.5rem;
  position: relative;
  top: 0;
  transition: top 0.2s ease;
}

.email-section {
  margin-bottom: 0.5rem;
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

.project-item {
  padding: 0.5rem;
  cursor: pointer;
  border-bottom: 1px solid #f5f5f5;
  transition: background-color 0.2s ease;
}

.project-item:hover {
  background-color: #f5f5f5;
}

.project-item.selected {
  background-color: #e3f2fd;
}

.project-number {
  font-weight: 500;
  color: #1e88e5;
  font-size: 0.875rem;
}

.project-name {
  color: #666;
  font-size: 0.75rem;
  margin-top: 0.125rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.more-results {
  padding: 0.5rem;
  text-align: center;
  color: #666;
  font-size: 0.75rem;
  background: #f5f5f5;
}

.selected-project {
  margin-top: 0.5rem;
  padding: 0.5rem;
  background: #e3f2fd;
  border-radius: 4px;
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.project-info {
  flex: 1;
  min-width: 0;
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
}

.clear-button:hover {
  background: #d32f2f;
  color: white;
}

.email-title {
  font-size: 0.75rem;
  color: #1e88e5;
  margin-bottom: 0.375rem;
  font-weight: 500;
}
</style>