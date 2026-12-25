// The one thing the page can ask this shell for: itself, as a PDF file
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("popRocks", { savePdf: (name) => ipcRenderer.invoke("pdf", name) });
