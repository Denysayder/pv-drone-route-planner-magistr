import {installUkrainianValidation} from './formValidation';
import { createApp } from "vue";
import App from "./App.vue";
import { router } from "./router";
import "ol/ol.css";
import "./styles.css";
import "./workspace.css";
installUkrainianValidation();
createApp(App).use(router).mount("#app");
