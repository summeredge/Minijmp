import { createApp } from 'vue'
import App from './App.vue'
import { installDialogDrag } from './dialogDrag'
import './style.css'

installDialogDrag()
createApp(App).mount('#app')
