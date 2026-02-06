/*
 * Author: Yu Zha, Machine Learning Researcher at Jaeger Gruppe. All rights reserved. Licensed under the MIT license.
 * See LICENSE in the project root for license information.
 */

/* global document, Office */
import { createApp } from 'vue';
import App from './App.vue'; 
import 'bootstrap/dist/css/bootstrap.min.css';
import axios from 'axios';
import 'vue-select/dist/vue-select.css'

function updateTaskPaneUI(item) {
  if (item != null) {
    const vueApp = window.vueAppInstance;
    if (vueApp) {
      if (item.subject) {
        vueApp.updateEmailSubject(item.subject);
      }
    }
  }
}

async function checkPinState() {
  return new Promise((resolve) => {
    try {
      // 检查taskPaneStatus API是否可用
      if (Office.context.ui && Office.context.ui.taskPaneStatus) {
        Office.context.ui.taskPaneStatus.getAsync((result) => {
          if (result.status === Office.AsyncResultStatus.Succeeded) {
            resolve(result.value === 'Pinned');
          } else {
            console.warn('获取任务窗格状态失败，默认为已固定');
            resolve(true);
          }
        });
      } else {
        console.warn('任务窗格状态API不可用，默认为已固定');
        resolve(true);
      }
    } catch (error) {
      console.error('检查固定状态时出错:', error);
      resolve(true);
    }
  });
}

async function itemChanged(eventArgs) {
  const isPinned = await checkPinState();
  const vueApp = window.vueAppInstance;
  if (vueApp) {
    if (!isPinned) {
      vueApp.resetState();
    }
    updateTaskPaneUI(Office.context.mailbox.item);
  }
}

Office.onReady(() => {
  const app = createApp(App);
  const vm = app.mount('#app');
  
  window.vueAppInstance = vm;
  
  Office.context.mailbox.addHandlerAsync(Office.EventType.ItemChanged, itemChanged);
  
  updateTaskPaneUI(Office.context.mailbox.item);
});