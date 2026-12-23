import api from './api'

const ml = {
  predict: (data) => api.post('/api/ml/predict', data),
  predictFull: (data) => api.post('/api/ml/predict/full', data),
  predictCity: (data) => api.post('/api/ml/predict/city', data),
  uploadDataset: (formData) => api.post('/api/ml/upload-dataset', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  uploadedDataset: () => api.get('/api/ml/uploaded-dataset'),
  districts: () => api.get('/api/ml/districts'),
  modelInfo: () => api.get('/api/ml/model-info'),
  featureImportance: () => api.get('/api/ml/feature-importance'),
  health: () => api.get('/api/ml/health'),
  datasets: () => api.get('/api/ml/datasets'),
  analytics: () => api.get('/api/ml/analytics'),
  // Upgraded multi-disease & multi-district surveillance APIs
  surveillanceCatalog: () => api.get('/api/ml/surveillance/catalog'),
  surveillanceRecords: (params) => api.get('/api/ml/surveillance/records', { params }),
  surveillanceExportCsv: (params) => api.get('/api/ml/surveillance/export-csv', { params, responseType: 'blob' }),
  surveillanceSampleCsv: () => api.get('/api/ml/surveillance/sample-csv', { responseType: 'blob' }),
  surveillanceRefresh: () => api.post('/api/ml/surveillance/refresh'),
  surveillanceValidationReport: () => api.get('/api/ml/surveillance/validation-report'),
}

export default ml
