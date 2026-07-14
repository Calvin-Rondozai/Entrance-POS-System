const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("electronAPI", {
  getPrinters: () => ipcRenderer.invoke("get-printers"),
  getAssetDataUrl: (filename) => ipcRenderer.invoke("get-asset-data-url", filename),
  saveFile: (opts) => ipcRenderer.invoke("save-file", opts),
  savePdf: (opts) => ipcRenderer.invoke("save-pdf", opts),
  openCustomerDisplay: () => ipcRenderer.invoke("open-customer-display"),
  sendCustomerUpdate: (payload) => ipcRenderer.send("customer-cart-update", payload),
  onCustomerUpdate: (callback) => ipcRenderer.on("customer-cart-update", (_event, payload) => callback(payload)),
});
