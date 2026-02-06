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
  <div class="file-uploader">
    <div 
      class="upload-zone"
      :class="{ 
        'is-dragging': isDragging,
        'has-file': files.length > 0 
      }"
      @dragenter.prevent="isDragging = true"
      @dragleave.prevent="isDragging = false"
      @dragover.prevent
      @drop.prevent="handleDrop"
    >
      <div v-if="files.length === 0" class="upload-content">
        <div class="upload-area">
          <i class="fas fa-file-import upload-icon"></i>
          <span class="upload-text">Datei hierher ziehen oder klicken</span>
          <input 
            type="file" 
            ref="fileInput"
            @change="handleFileSelect"
            multiple
            class="file-input"
          >
        </div>
        <div v-if="duplicateWarning" class="duplicate-warning">
          <i class="fas fa-exclamation-triangle"></i>
          {{ duplicateWarning }}
        </div>
      </div>
      
      <div v-else class="file-status">
        <div class="file-info">
          <span class="file-name">{{ files[0].name }}</span>
          <span class="status-text" :class="files[0].status">
            {{ files[0].message || getProgressText(files[0]) }}
          </span>
        </div>
        <button 
          v-if="!files[0].uploading"
          class="clear-button"
          @click="removeFile(0)"
        >
          ×
        </button>
      </div>
    </div>
  </div>
</template>

<script>
export default {
  name: 'FileUploader',
  data() {
    return {
      isDragging: false,
      files: [],
      duplicateWarning: ''
    }
  },
  methods: {
    handleDrop(e) {
      this.isDragging = false;
      const files = Array.from(e.dataTransfer.files);
      this.addFiles(files);
    },
    handleFileSelect(e) {
      const files = Array.from(e.target.files);
      this.addFiles(files);
    },
    async handleCurrentEmail() {
      let emailFile;
      try {
        const item = Office.context.mailbox.item;
        if (!item) {
          throw new Error('No email selected');
        }

        emailFile = {
          name: `${item.subject || 'Email'}.eml`,
          progress: 0,
          uploading: false,
          status: 'pending'
        };

        this.files.push(emailFile);
        emailFile.uploading = true;
        emailFile.status = 'uploading';

        const [emailContent, htmlContent, attachments, internetHeaders] = await Promise.all([
          new Promise((resolve, reject) => {
            item.body.getAsync('text', (result) => {
              if (result.status === Office.AsyncResultStatus.Succeeded) {
                resolve(result.value);
              } else {
                reject(new Error('Failed to get email text content'));
              }
            });
          }),
          new Promise((resolve, reject) => {
            item.body.getAsync('html', (result) => {
              if (result.status === Office.AsyncResultStatus.Succeeded) {
                resolve(result.value);
              } else {
                console.warn('Failed to get HTML content, falling back to text only:', result.error);
                resolve('');
              }
            });
          }),
          new Promise((resolve, reject) => {
            if (!item.attachments) {
              resolve([]);
              return;
            }
            try {
              const attachments = item.attachments;
              resolve(Array.isArray(attachments) ? attachments : []);
            } catch (error) {
              console.error('Error getting attachments:', error);
              resolve([]);
            }
          }),
          new Promise((resolve) => {
            try {
              if (Office.context.mailbox.item.internetHeaders) {
                Office.context.mailbox.item.internetHeaders.getAsync((result) => {
                  if (result.status === Office.AsyncResultStatus.Succeeded) {
                    resolve(result.value);
                  } else {
                    resolve({});
                  }
                });
              } else {
                resolve({});
              }
            } catch (error) {
              console.error('Error getting internet headers:', error);
              resolve({});
            }
          })
        ]);

        if (!emailContent) {
          throw new Error('Email content is empty');
        }

        const getRecipients = (recipients) => {
          if (!recipients || !Array.isArray(recipients)) return '';
          return recipients.map(recipient => {
            const name = recipient.displayName || '';
            const email = recipient.emailAddress || '';
            if (name && email && name !== email) {
              return `"${name}" <${email}>`;
            }
            return email;
          }).join(', ');
        };

        const getSender = (sender) => {
          if (!sender) return '';
          const name = sender.displayName || '';
          const email = sender.emailAddress || '';
          if (name && email && name !== email) {
            return `"${name}" <${email}>`;
          }
          return email;
        };

        const emailMetadata = {
          subject: item.subject || 'No Subject',
          from: getSender(item.from),
          to: getRecipients(item.to),
          cc: getRecipients(item.cc),
          bcc: getRecipients(item.bcc),
          conversationId: item.conversationId || '',
          dateTimeCreated: item.dateTimeCreated?.toISOString() || new Date().toISOString(),
          attachmentNames: attachments.map(att => att.name).join(';')
        };

        const boundary = `----=_Part_${Date.now()}_${Math.random().toString(36).substring(2)}`;
        
        const encodeHeaderValue = (value, charset = 'UTF-8') => {
          if (!value) return '';
          
          if (/[^\x00-\x7F]/.test(value)) {
            return `=?${charset}?B?${btoa(unescape(encodeURIComponent(value)))}?=`;
          }
          return value;
        };
        const hasHtmlContent = htmlContent && htmlContent.trim().length > 0;
        
        const mainBoundary = `----=_MainPart_${Date.now()}_${Math.random().toString(36).substring(2)}`;
        const altBoundary = `----=_AltPart_${Date.now()}_${Math.random().toString(36).substring(2)}`;
        
        let messageId;
        try {
          if (item.internetMessageId) {
            messageId = item.internetMessageId;
          } else {
            const domain = 'outlook.office.com';
            const randomId = `${Date.now()}.${Math.random().toString(36).substring(2)}`;
            messageId = `<${randomId}@${domain}>`;
          }
        } catch (error) {
          const domain = 'outlook.office.com';
          const randomId = `${Date.now()}.${Math.random().toString(36).substring(2)}`;
          messageId = `<${randomId}@${domain}>`;
          console.warn('Failed to get original Message-ID, using generated one:', error);
        }
        
        const emlContent = [
          `From: ${encodeHeaderValue(emailMetadata.from)}`,
          `To: ${encodeHeaderValue(emailMetadata.to)}`,
          emailMetadata.cc ? `Cc: ${encodeHeaderValue(emailMetadata.cc)}` : '',
          emailMetadata.bcc ? `Bcc: ${encodeHeaderValue(emailMetadata.bcc)}` : '',
          `Subject: ${encodeHeaderValue(emailMetadata.subject)}`,
          `Date: ${emailMetadata.dateTimeCreated}`,
          `Message-ID: ${messageId}`,
          `X-Mailer: Microsoft Outlook`,
          `MIME-Version: 1.0`,
          `Content-Type: multipart/mixed; boundary="${mainBoundary}"`,
          `X-Unsent: 0`
        ];
        
        if (internetHeaders && Object.keys(internetHeaders).length > 0) {
          Object.keys(internetHeaders).forEach(key => {
            emlContent.push(`${key}: ${internetHeaders[key]}`);
          });
        }
        
        emlContent.push('');
        
        emlContent.push(`--${mainBoundary}`);
        
        if (hasHtmlContent) {
          emlContent.push('Content-Type: multipart/alternative; boundary="' + altBoundary + '"');
          emlContent.push('');
          
          emlContent.push(`--${altBoundary}`);
          emlContent.push('Content-Type: text/plain; charset=UTF-8');
          emlContent.push('Content-Transfer-Encoding: quoted-printable');
          emlContent.push('');
          emlContent.push(
            emailContent.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\xFF=]/g, (c) => {
              const hex = c.charCodeAt(0).toString(16).toUpperCase();
              return `=${hex.padStart(2, '0')}`;
            }).replace(/(\r?\n)/g, '\r\n').replace(/[\t ]+$/gm, (s) => {
              return s.split('').map(c => `=${c.charCodeAt(0).toString(16).toUpperCase()}`).join('');
            })
          );
          emlContent.push('');
          
          emlContent.push(`--${altBoundary}`);
          emlContent.push('Content-Type: text/html; charset=UTF-8');
          emlContent.push('Content-Transfer-Encoding: quoted-printable');
          emlContent.push('');
          
          const processedHtmlContent = htmlContent
            .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\xFF=]/g, (c) => {
              const hex = c.charCodeAt(0).toString(16).toUpperCase();
              return `=${hex.padStart(2, '0')}`;
            })
            .replace(/(\r?\n)/g, '\r\n')
            .replace(/[\t ]+$/gm, (s) => {
              return s.split('').map(c => `=${c.charCodeAt(0).toString(16).toUpperCase()}`).join('');
            });
          
          emlContent.push(processedHtmlContent);
          emlContent.push('');
          
          emlContent.push(`--${altBoundary}--`);
          emlContent.push('');
        } else {
          emlContent.push('Content-Type: text/plain; charset=UTF-8');
          emlContent.push('Content-Transfer-Encoding: quoted-printable');
          emlContent.push('');
          emlContent.push(
            emailContent.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\xFF=]/g, (c) => {
              const hex = c.charCodeAt(0).toString(16).toUpperCase();
              return `=${hex.padStart(2, '0')}`;
            }).replace(/(\r?\n)/g, '\r\n').replace(/[\t ]+$/gm, (s) => {
              return s.split('').map(c => `=${c.charCodeAt(0).toString(16).toUpperCase()}`).join('');
            })
          );
          emlContent.push('');
        }
        
        const attachmentResults = await Promise.all(attachments.map(async (att) => {
          try {
            const attachmentContent = await new Promise((resolve, reject) => {
              if (att.getAsync) {
                att.getAsync((result) => {
                  if (result.status === Office.AsyncResultStatus.Succeeded) {
                    resolve(result.value);
                  } else {
                    reject(new Error(`Failed to get attachment content: ${att.name}`));
                  }
                });
              } else {
                resolve({ content: att.content, contentType: att.contentType });
              }
            });
            
            const contentType = attachmentContent.contentType || att.contentType || 'application/octet-stream';
            
            const encodedFilename = encodeURIComponent(att.name);
            
            let base64Content = '';
            if (attachmentContent.content instanceof ArrayBuffer) {
              const uint8Array = new Uint8Array(attachmentContent.content);
              const chunkSize = 8192;
              let result = '';
              for (let i = 0; i < uint8Array.length; i += chunkSize) {
                const chunk = uint8Array.slice(i, i + chunkSize);
                result += String.fromCharCode.apply(null, chunk);
              }
              base64Content = btoa(result);
            } else if (typeof attachmentContent.content === 'string') {
              base64Content = btoa(unescape(encodeURIComponent(attachmentContent.content)));
            } else {
              console.warn('Unexpected attachment content type:', typeof attachmentContent.content);
              base64Content = btoa('Attachment content could not be processed');
            }
            
            const formattedBase64 = base64Content.match(/.{1,76}/g).join('\r\n');
            
            return [
              `--${mainBoundary}`,
              `Content-Type: ${contentType}; name="${encodeHeaderValue(att.name)}"`,
              `Content-Transfer-Encoding: base64`,
              `Content-Disposition: attachment; filename*=UTF-8''${encodedFilename}`,
              '',
              formattedBase64,
              ''
            ];
          } catch (error) {
            console.error('Error processing attachment:', error);
            return [];
          }
        }));
        
        for (const attachmentLines of attachmentResults) {
          for (const line of attachmentLines) {
            emlContent.push(line);
          }
        }
        emlContent.push(`--${mainBoundary}--`);

        const emlBlob = new Blob([emlContent.join('\r\n')], {
          type: 'message/rfc822'
        });

        const emlFile = new File([emlBlob], emailFile.name, { type: 'message/rfc822' });
        
        emailFile.file = emlFile;
        emailFile.status = 'pending';
        
        try {
          const formData = new FormData();
          formData.append('file', emlFile);

          const response = await fetch('/process-email/', {
            method: 'POST',
            body: formData
          });

          if (!response.ok) {
            throw new Error(`Server responded with ${response.status}: ${response.statusText}`);
          }

          const data = await response.json();
          
          if (data.type === 'duplicate_email') {
            emailFile.uploading = false;
            emailFile.status = 'warning';
            emailFile.progress = 100;
            emailFile.message = data.message || 'Diese E-Mail wurde bereits hochgeladen.';
            this.duplicateWarning = emailFile.message;
            this.files = [];
            this.$emit('files-selected', data);
            return;
          }
          
          if (data.type === 'new_email') {
            emailFile.uploading = false;
            emailFile.status = 'success';
            emailFile.progress = 100;
            await this.$emit('files-selected', data);
          }
        } catch (error) {
          console.error('Error uploading email:', error);
          emailFile.status = 'error';
          emailFile.errorMessage = error.message || 'Fehler beim Hochladen der E-Mail';
          return;
        }
        
      } catch (error) {
        console.error('Error processing email:', error);
        emailFile.status = 'error';
        emailFile.errorMessage = error.message || 'Fehler beim Verarbeiten der E-Mail';
      } finally {
        emailFile.uploading = false;
      }
    },
    addFiles(files) {
      const validFiles = files.filter(file => {
        const isValid = file.name.toLowerCase().endsWith('.msg') || file.name.toLowerCase().endsWith('.eml');
        if (!isValid) {
          console.error('Invalid file type:', file.name);
        }
        return isValid;
      });

      if (validFiles.length === 0) {
        console.error('No valid files selected');
        return;
      }

      const newFiles = validFiles.map(file => ({
        file,
        name: file.name,
        progress: 0,
        uploading: false,
        status: 'pending'
      }));
      
      this.files.push(...newFiles);
      this.uploadFiles(newFiles);
    },
    async uploadFiles(files) {
      for (const fileObj of files) {
        fileObj.uploading = true;
        fileObj.status = 'uploading';
        fileObj.progress = 0;

        try {
          const formData = new FormData();
          formData.append('file', fileObj.file);
          
          await new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', '/process-email/', true);
            xhr.setRequestHeader('Connection', 'keep-alive');
            xhr.setRequestHeader('Keep-Alive', 'timeout=600');
            xhr.timeout = 600000;

            xhr.ontimeout = () => {
              console.warn('Request timeout - retrying...');
              fileObj.status = 'retrying';
              xhr.open('POST', '/process-email/', true);
              xhr.send(formData);
            };

            xhr.upload.onprogress = (progressEvent) => {
              if (progressEvent.lengthComputable) {
                const percentCompleted = Math.round((progressEvent.loaded * 100) / progressEvent.total);
                fileObj.progress = percentCompleted;
                console.log(`Upload progress: ${percentCompleted}%`);
              }
            };

            const heartbeat = setInterval(() => {
              if (xhr.readyState === XMLHttpRequest.OPEN || xhr.readyState === XMLHttpRequest.LOADING) {
                const ping = new XMLHttpRequest();
                ping.open('HEAD', '/process-email/', true);
                ping.send();
              }
            }, 30000); 

            xhr.onload = async () => {
              clearInterval(heartbeat);
              if (xhr.status >= 200 && xhr.status < 300) {
                fileObj.progress = 100;
                try {
                  const data = JSON.parse(xhr.responseText);
                  if (data.type === 'duplicate_email') {
                    fileObj.uploading = false;
                    fileObj.status = 'warning';
                    fileObj.message = data.message || 'Diese E-Mail wurde bereits hochgeladen.';
                    this.$emit('files-selected', data);
                    resolve();
                    return;
                  }
                  if (data.type === 'new_email') {
                    fileObj.uploading = false;
                    fileObj.status = 'success';
                    await this.$emit('files-selected', data);
                    resolve();
                  }
                } catch (error) {
                  reject(new Error('Invalid JSON response'));
                }
              } else {
                fileObj.status = 'error';
                try {
                  const errorData = JSON.parse(xhr.responseText);
                  fileObj.errorMessage = errorData.detail || `Upload fehlgeschlagen: ${xhr.status}`;
                } catch {
                  fileObj.errorMessage = `Upload fehlgeschlagen: ${xhr.status}`;
                }
                reject(new Error(fileObj.errorMessage));
              }
            };

            xhr.onerror = () => {
              clearInterval(heartbeat);
              reject(new Error('Network error occurred'));
            };

            xhr.send(formData);
          });
        } catch (error) {
          fileObj.status = 'error';
          fileObj.errorMessage = error.message || 'Ein unerwarteter Fehler ist aufgetreten';
          console.error('Upload error:', error);
        } finally {
          fileObj.uploading = false;
        }
      }
    },
    getProgressText(file) {
      if (file.uploading) {
        return 'Wird hochgeladen...';
      } else if (file.status === 'success') {
        return 'Erfolgreich hochgeladen';
      } else if (file.status === 'warning') {
        return file.message || 'Warnung';
      } else if (file.status === 'error') {
        return file.errorMessage || 'Fehler beim Hochladen';
      } else {
        return 'Bereit zum Hochladen';
      }
    },
    removeFile(index) {
      this.files.splice(index, 1);
      this.$emit('file-removed');
    }
  }
}
</script>

<style scoped>
.file-uploader {
  margin-bottom: 0.25rem;
}

.upload-zone {
  border: 1px dashed #1e88e5;
  border-radius: 4px;
  padding: 0.375rem 0.75rem;
  transition: all 0.2s ease;
  background: rgba(30, 136, 229, 0.02);
  min-height: 2rem;
}

.upload-zone.has-file {
  background: #e3f2fd;
  border-style: solid;
}

.upload-content {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 0.5rem;
}

.upload-area {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.5rem;
  cursor: pointer;
}

.email-upload-area {
  display: flex;
  justify-content: center;
}

.upload-icon {
  font-size: 0.875rem;
  color: #1e88e5;
}

.upload-text {
  font-size: 0.75rem;
  color: #666;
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

.file-status {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}

.file-info {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
}

.file-name {
  font-size: 0.75rem;
  color: #1565c0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.status-text {
  font-size: 0.75rem;
}

.status-text.success {
  color: #2e7d32;
}

.status-text.warning {
  color: #ff9800;
}

.status-text.error {
  color: #c62828;
}

.status-text.uploading,
.status-text.processing {
  color: #1565c0;
}

.clear-button {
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
}

.clear-button:hover {
  background: #d32f2f;
  color: white;
}

.file-input {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
  z-index: 1;
}

.duplicate-warning {
  margin-top: 0.5rem;
  padding: 0.5rem;
  background-color: #fff3e0;
  border: 1px solid #ff9800;
  border-radius: 4px;
  color: #ff9800;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.75rem;
}

.duplicate-warning i {
  font-size: 0.875rem;
}
</style>