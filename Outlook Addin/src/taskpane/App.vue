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
  <div id="app" :style="{ fontSize: baseFontSize + 'px' }">
    <LoadingScreen v-if="loading" />
    <div v-else class="app-container">
      <div class="header-section">
        <div class="brand">
          <img src="assets/cropped-jg-favicon.png" alt="Jaeger Gruppe Logo" class="logo">
          <h1>Digitale Poststelle</h1>
          <div class="nav-buttons">
            <button class="refresh-button" @click="refreshCache" :disabled="isRefreshing">
              <i class="fas fa-sync-alt" :class="{ 'fa-spin': isRefreshing }"></i>
            </button>
            <button class="upload-button" @click="handleCurrentEmail" :disabled="classification && classification.isDuplicate">
              <i class="fas fa-envelope"></i>
              Aktuelle E-Mail hochladen(Beta)
            </button>
          </div>
        </div>
        <div v-if="classification && classification.isDuplicate" class="duplicate-message">
          {{ classification.message }}
        </div>
        <FileUploader ref="fileUploader" @files-selected="handleFiles" @file-removed="resetState" :disabled="classification && classification.isDuplicate" />
      </div>

      <div v-if="classification && !classification.isDuplicate" class="main-content">
        <div class="content-grid">
          <div class="grid-item labels-section">
            <LabelSelector 
              :labels="classification"
              :selectedProject="selectedProject"
              @major-selected="handleMajorLabel"
              @minor-selected="handleMinorLabel"
              @json-updated="handleJsonUpdate"
            />
          </div>
          
          <div class="grid-item projects-section">
            <ProjectSelector 
              v-if="projects"
              :projectsData="projects"
              :emailSubject="subject"
              @project-selected="handleProject"
            />
            <PartnerSelector
              v-if="partners && selectedProject"
              :partners="partners"
              :selectedProjectNumber="selectedProject.KSTNUMMER"
              @partner-selected="handlePartnerSelect"
            />
            <VorgangInput
              :vorgangData="vorgang"
              :selectedProject="selectedProject"
              @vorgang-updated="handleVorgangUpdate"
            />
            <StichworInput
              :stichworData="stichwort"
              :selectedProject="selectedProject"
              @stichwor-updated="handleStichworUpdate"
            />
          </div>
        </div>

        <div v-if="outputJson" class="footer-section">
          <div class="json-preview-toggle">
            <button class="toggle-button" @click="showJson = !showJson">
              JSON {{ showJson ? '▼' : '▲' }}
            </button>
            <pre v-if="showJson" class="json-content">{{ JSON.stringify(outputJson, null, 2) }}</pre>
          </div>
          
          <div class="save-container">
            <div v-if="saveMessage" :class="['save-message', saveStatus]">
              {{ saveMessage }}
            </div>
            <button 
              class="save-button" 
              @click="saveToCloud"
              :disabled="!canSave || isSaved || isSaving"
            >
              <span class="button-content">
                <i v-if="isSaving" class="fas fa-spinner fa-spin"></i>
                <i v-else-if="isSaved" class="fas fa-check"></i>
                <i v-else class="fas fa-cloud-upload-alt"></i>
                {{ buttonText }}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import '@fortawesome/fontawesome-free/css/all.css';
import LoadingScreen from './components/LoadingScreen.vue';
import FileUploader from './components/FileUploader.vue';
import LabelSelector from './components/LabelSelector.vue';
import ProjectSelector from './components/ProjectSelector.vue';
import VorgangInput from './components/VorgangInput.vue';
import PartnerSelector from './components/PartnerSelector.vue';
import StichworInput from './components/StichworInput.vue';

export default {
  name: 'App',
  components: {
    LoadingScreen,
    FileUploader,
    LabelSelector,
    ProjectSelector,
    PartnerSelector,
    VorgangInput,
    StichworInput
  },
  data() {
    return {
      loading: true,
      isRefreshing: false,
      classification: null,
      projects: null,
      selectedProject: null,
      outputJson: null,
      showJson: false,
      fileId: null,
      subject: null,
      saveMessage: '',
      saveStatus: '',
      isSaved: false,
      isSaving: false,
      baseFontSize: 16,
      partners: null,
      originalVorgangData: [],
      originalStichworData: [],
      emailStates: new Map()
    }
  },
  computed: {
    canSave() {
      return this.outputJson && 
             this.outputJson.doktyp && 
             this.outputJson.kstnummer &&
             !this.isSaved;
    },
    buttonText() {
      if (this.isSaving) {
        return 'Wird gespeichert...';
      }
      if (this.isSaved) {
        return 'Gespeichert';
      }
      return 'In der Cloud speichern';
    }
  },
  mounted() {
    setTimeout(() => {
      this.loading = false;
    }, 2000);
    this.updateFontSize();
    window.addEventListener('resize', this.updateFontSize);
  },
  beforeUnmount() {
    window.removeEventListener('resize', this.updateFontSize);
  },
  methods: {
    async handleCurrentEmail() {
      // 获取FileUploader组件实例
      const fileUploaderComponent = this.$refs.fileUploader;
      if (fileUploaderComponent) {
        await fileUploaderComponent.handleCurrentEmail();
      }
    },
    addCategoryToEmail() {
      try {
        // Kategorie zur E-Mail hinzufügen
        Office.context.mailbox.item.categories.addAsync(
          ['Hochgeladen'],
          (result) => {
            if (result.status === Office.AsyncResultStatus.Succeeded) {
              console.log('Kategorie erfolgreich zur E-Mail hinzugefügt');
            } else {
              console.error('Fehler beim Hinzufügen der Kategorie zur E-Mail:', result.error);
            }
          }
        );
      } catch (error) {
        console.error('Fehler beim Hinzufügen der Kategorie zur E-Mail:', error);
      }
    },
    updateEmailSubject(subject) {
      const currentItem = Office.context.mailbox.item;
      const itemId = currentItem ? currentItem.itemId : null;
      
      if (itemId) {
        if (this.subject && this.subject !== subject) {
          this.emailStates.set(itemId, {
            classification: this.classification,
            projects: this.projects,
            selectedProject: this.selectedProject,
            outputJson: this.outputJson,
            fileId: this.fileId,
            subject: this.subject,
            vorgang: this.vorgang,
            stichwort: this.stichwort,
            partners: this.partners,
            originalVorgangData: this.originalVorgangData,
            originalStichworData: this.originalStichworData,
            isSaved: this.isSaved,
            isSaving: this.isSaving,
            saveMessage: this.saveMessage,
            saveStatus: this.saveStatus
          });
        }

        const savedState = this.emailStates.get(itemId);
        if (savedState) {
          Object.assign(this, savedState);
          return;
        }
      }
      
      this.resetState();
      this.subject = subject;
      if (this.outputJson) {
        this.outputJson = {
          ...this.outputJson,
          subject: subject
        };
      }
    },

    resetState() {
      this.classification = null;
      this.projects = null;
      this.selectedProject = null;
      this.outputJson = null;
      this.partners = null;
      this.originalVorgangData = [];
      this.originalStichworData = [];
      this.isSaved = false;
      this.isSaving = false;
      this.saveMessage = '';
      this.saveStatus = '';
    },
    
    async refreshCache() {
      if (this.isRefreshing) return;
      
      this.isRefreshing = true;
      try {
        const response = await fetch('/refresh-cache/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json'
          }
        });
        
        if (!response.ok) {
          throw new Error(`Aktualisierung fehlgeschlagen: ${response.status}`);
        }
        
        window.location.reload();
        
      } catch (error) {
        console.error('Cache-Aktualisierung fehlgeschlagen:', error);
        Office.context.ui.displayDialogAsync('Cache-Aktualisierung fehlgeschlagen. Bitte versuchen Sie es später erneut', { height: 20, width: 30 });
      } finally {
        this.isRefreshing = false;
      }
    },
    async handleFiles(fileData) {
      const currentItem = Office.context.mailbox.item;
      const itemId = currentItem ? currentItem.itemId : null;
      
      try {
        if (fileData.type === 'duplicate_email') {
          this.classification = {
            message: fileData.message || 'Diese E-Mail wurde bereits hochgeladen.',
            isDuplicate: true
          };
          this.projects = null;
          this.partners = null;
          this.fileId = null;
          this.subject = null;
          this.vorgang = null;
          this.stichwort = null;
          this.outputJson = null;
          if (itemId) {
            this.emailStates.delete(itemId);
          }
          
          // E-Mail mit gelber Kategorie 'Hochgeladen' markieren, auch bei Duplikaten
          try {
            // Prüfen, ob die Kategorie bereits existiert
            Office.context.mailbox.masterCategories.getAsync((result) => {
              if (result.status === Office.AsyncResultStatus.Succeeded) {
                const categories = result.value;
                const hochgeladenCategory = categories.find(cat => cat.displayName === 'Hochgeladen');
                
                if (!hochgeladenCategory) {
                  // Kategorie erstellen, wenn sie nicht existiert
                  Office.context.mailbox.masterCategories.addAsync(
                    [{ displayName: 'Hochgeladen', color: Office.MailboxEnums.CategoryColor.Preset3 }],
                    (addResult) => {
                      if (addResult.status === Office.AsyncResultStatus.Succeeded) {
                        // Kategorie zur E-Mail hinzufügen
                        this.addCategoryToEmail();
                      }
                    }
                  );
                } else {
                  // Kategorie zur E-Mail hinzufügen, wenn sie bereits existiert
                  this.addCategoryToEmail();
                }
              }
            });
          } catch (categoryError) {
            console.error('Fehler beim Kategorisieren der E-Mail:', categoryError);
          }
          
          return fileData;
        }
        
        if (fileData.type === 'new_email') {
          const data = fileData.data;
          this.classification = data.classification;
          this.projects = data.projects;
          this.partners = data.partners;
          this.fileId = data.file_id;
          this.subject = data.metadata?.subject;
          this.vorgang = data.vorgang;
          this.stichwort = data.stichwort;
        } else {
          this.classification = fileData.classification;
          this.projects = fileData.projects;
          this.partners = fileData.partners;
          this.fileId = fileData.file_id;
          this.subject = fileData.metadata?.subject;
          this.vorgang = fileData.vorgang;
          this.stichwort = fileData.stichwort;
        }

        this.outputJson = {
          file_id: this.fileId,
          subject: this.subject,
          kstnummer: '',
          kstzaehler: '',
          kstname: '',
          doktyp: '',
          vorgang: [],
          stichwort: []
        };
        
        if (itemId) {
          this.emailStates.set(itemId, {
            classification: this.classification,
            projects: this.projects,
            selectedProject: this.selectedProject,
            outputJson: this.outputJson,
            fileId: this.fileId,
            subject: this.subject,
            vorgang: this.vorgang,
            stichwort: this.stichwort,
            partners: this.partners,
            isSaved: this.isSaved
          });
        }
        return fileData;
      } catch (error) {
        console.error('Error handling files:', error);
      }
    },
    handleProject(projectInfo) {
      this.selectedProject = projectInfo.project;
      if (this.outputJson) {
        this.outputJson = {
          ...this.outputJson,
          kstnummer: projectInfo.project.KSTNUMMER || '',
          kstzaehler: projectInfo.project.KSTZAEHLER?.toString() || '',
          kstname: projectInfo.project.display_name || ''
        };
      }
    },

    handlePartnerSelect(partner) {
      if (this.outputJson && partner) {
        this.outputJson = {
          ...this.outputJson,
          GPFILTER: partner.GPFILTER,
          GPNAME1: partner.GPNAME1,
          GPNUMMER: partner.GPNUMMER,
          GPORT: partner.GPORT,
          GPPLZ: partner.GPPLZ,
          GPStrasse: partner.GPStrasse,
          GPZAEHLER: partner.GPZAEHLER,
          BETRIEBNUMMER: partner.BETRIEBNUMMER
        };
      } else if (this.outputJson) {
        const {
          GPFILTER, GPNAME1, GPNUMMER, GPORT, GPPLZ, GPStrasse, GPZAEHLER, betriebnummer,
          ...rest
        } = this.outputJson;
        this.outputJson = rest;
      }
    },
    handleJsonUpdate(json) {
      this.outputJson = {
        file_id: this.fileId,
        subject: this.subject,
        kstnummer: json.KSTNUMMER || '',
        kstzaehler: json.KSTZAEHLER?.toString() || '',
        kstname: json.KSTNAME || '',
        doktyp: json.DOKTYP || '',
      };
    },
    async saveToCloud() {
      this.isSaving = true;
      this.saveMessage = 'Bitte warten Sie, während das Dokument gespeichert wird...';
      this.saveStatus = 'info';
      
      try {
        const response = await fetch('/save-document/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json'
          },
          body: JSON.stringify(this.outputJson)
        });
        
        const responseData = await response.json();
        
        if (!response.ok || !responseData.success) {
          let errorMessage = `Fehler ${response.status}: ${response.statusText}`;
          
          if (responseData.error) {
            if (typeof responseData.error === 'object' && responseData.error.status_code) {
              errorMessage = `Fehler ${responseData.error.status_code}: ${responseData.error.error || 'Unbekannter Fehler'}`;
            } else {
              errorMessage = `Fehler: ${JSON.stringify(responseData.error)}`;
            }
          }
          
          throw new Error(errorMessage);
        }
        
        this.saveMessage = 'Dokument wurde erfolgreich gespeichert';
        this.saveStatus = 'success';
        this.isSaved = true;
        
        // E-Mail mit gelber Kategorie 'Hochgeladen' markieren
        try {
          // Prüfen, ob die Kategorie bereits existiert
          Office.context.mailbox.masterCategories.getAsync((result) => {
            if (result.status === Office.AsyncResultStatus.Succeeded) {
              const categories = result.value;
              const hochgeladenCategory = categories.find(cat => cat.displayName === 'Hochgeladen');
              
              if (!hochgeladenCategory) {
                // Kategorie erstellen, wenn sie nicht existiert
                Office.context.mailbox.masterCategories.addAsync(
                  [{ displayName: 'Hochgeladen', color: Office.MailboxEnums.CategoryColor.Preset3 }],
                  (addResult) => {
                    if (addResult.status === Office.AsyncResultStatus.Succeeded) {
                      // Kategorie zur E-Mail hinzufügen
                      this.addCategoryToEmail();
                    }
                  }
                );
              } else {
                // Kategorie zur E-Mail hinzufügen, wenn sie bereits existiert
                this.addCategoryToEmail();
              }
            }
          });
        } catch (categoryError) {
          console.error('Fehler beim Kategorisieren der E-Mail:', categoryError);
        }
        
      } catch (error) {
        this.saveMessage = `Speichern fehlgeschlagen: ${error.message}`;
        this.saveStatus = 'error';
        this.isSaved = false;
      } finally {
        this.isSaving = false;
      }
    },
    updateFontSize() {
      const width = window.innerWidth;
      const height = window.innerHeight;
      const baseSize = Math.min(width / 30, height / 40);
      this.baseFontSize = Math.max(12, Math.min(16, baseSize));
    },

    resetState() {
      this.classification = null;
      this.projects = null;
      this.selectedProject = null;
      this.outputJson = null;
      this.fileId = null;
      this.subject = null;
      this.saveMessage = '';
      this.saveStatus = '';
      this.isSaved = false;
      this.isSaving = false;
      this.partners = null;
      this.originalVorgangData = [];
      this.originalStichworData = [];
    },
    handleVorgangUpdate(vorgangList) {
      if (this.outputJson) {
        this.outputJson = {
          ...this.outputJson,
          vorgang: vorgangList
        };
      }
    },
    handleStichworUpdate(stichworList) {
      if (this.outputJson) {
        this.outputJson = {
          ...this.outputJson,
          stichwort: stichworList
        };
      }
    }
  }
}
</script>

<style>
.duplicate-message {
  background-color: #fff3cd;
  color: #856404;
  padding: 1rem;
  border-radius: 4px;
  margin-bottom: 0.5rem;
  text-align: center;
  border: 1px solid #ffeeba;
}

#app {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, 'Open Sans', 'Helvetica Neue', sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  color: #2c3e50;
  height: 100vh;
  display: flex;
  flex-direction: column;
  min-height: 300px;
  max-height: 100vh;
}

.app-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

.header-section {
  padding: 0.5rem;
  background: #f8f9fa;
  border-bottom: 1px solid #e9ecef;
}

.brand {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}

.nav-buttons {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.logo {
  width: 1.5rem;
  height: 1.5rem;
}

.brand h1 {
  font-size: 1rem;
  margin: 0;
  color: #1e88e5;
}

.refresh-button {
  background: transparent;
  border: none;
  color: #1e88e5;
  cursor: pointer;
  padding: 5px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  transition: all 0.3s ease;
}

.refresh-button:hover {
  background: rgba(30, 136, 229, 0.1);
}

.refresh-button:disabled {
  color: #ccc;
  cursor: not-allowed;
}

.refresh-button i {
  font-size: 1rem;
}

.upload-button {
  background-color: #1e88e5;
  color: white;
  border: none;
  border-radius: 4px;
  padding: 0.5rem 1rem;
  font-size: 0.75rem;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  z-index: 2;
}

.upload-button:hover {
  background-color: #1565c0;
}

.upload-button:disabled {
  background-color: #ccc;
  cursor: not-allowed;
}

.main-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-height: 0;
  position: relative;
}

.content-grid {
  display: flex;
  flex-direction: column;
  padding: 0.5rem;
  overflow-y: auto;
  gap: 0;
  padding-bottom: 7rem; 
}

.grid-item {
  background: #ffffff;
  border-radius: 4px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.1);
  width: 100%;
}

.labels-section {
  display: flex;
  flex-direction: column;
  margin-bottom: 0.5rem;
}

.projects-section {
  display: flex;
  flex-direction: column;
}

/* 底部固定区域样式 */
.footer-section {
  background: #ffffff;
  border-top: 1px solid #e9ecef;
  padding: 0.5rem;
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 10;
  box-shadow: 0 -2px 10px rgba(0,0,0,0.1);
}

.json-preview-toggle {
  margin-bottom: 10px;
}

.toggle-button {
  background: #1e88e5;
  color: white;
  border: none;
  padding: 5px 10px;
  border-radius: 4px;
  cursor: pointer;
}

.json-content {
  max-height: 100px;
  overflow-y: auto;
  background: #f8f9fa;
  padding: 8px;
  border-radius: 4px;
  font-size: 12px;
  margin-top: 5px;
  position: absolute;
  bottom: 100%;
  left: 0;
  right: 0;
  margin: 0;
  box-shadow: 0 -2px 10px rgba(0,0,0,0.1);
}

.save-container {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.save-button {
  background: #2e7d32;
  color: white;
  border: none;
  padding: 10px;
  border-radius: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.save-button:disabled {
  background: #ccc;
}

.save-message {
  padding: 8px;
  border-radius: 4px;
  text-align: center;
  font-size: 14px;
}

.save-message.success {
  background: #e8f5e9;
  color: #2e7d32;
}

.save-message.error {
  background: #ffebee;
  color: #c62828;
}

.save-message.info {
  background: #e3f2fd;
  color: #1565c0;
}

@media (max-width: 768px) {
  .content-grid {
    grid-template-columns: 1fr;
  }
}
</style>