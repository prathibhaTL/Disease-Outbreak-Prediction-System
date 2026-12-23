import { useEffect, useState } from 'react'
import Layout from '../../components/Layout'
import ml from '../../services/pipelineApi'
import { Storage } from '@mui/icons-material'

export default function DatasetInformation() {
  const [datasets, setDatasets] = useState([])
  const [trainingInfo, setTrainingInfo] = useState(null)

  useEffect(() => {
    ml.datasets().then(r => setDatasets(r.data.datasets || [])).catch(() => {})
    ml.modelInfo().then(r => setTrainingInfo(r.data.training_dataset)).catch(() => {})
  }, [])

  return (
    <Layout>
      <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Storage className="text-blue-400" /> Dataset Information
        </h1>

        {trainingInfo && (
          <div className="glass-card p-5">
            <h2 className="text-white font-semibold mb-2">Final Training Dataset</h2>
            <p className="text-gray-400 text-sm">Path: {trainingInfo.path}</p>
            <p className="text-gray-400 text-sm">Rows: {trainingInfo.rows} · Columns: {trainingInfo.columns?.length}</p>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {datasets.map(ds => (
            <div key={ds.name} className="glass-card p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-white font-semibold capitalize">{ds.name.replace('_', ' ')}</h3>
                {ds.is_placeholder && (
                  <span className="text-xs px-2 py-1 rounded-full bg-amber-500/10 text-amber-400">Placeholder</span>
                )}
              </div>
              <p className="text-gray-400 text-sm">File: datasets/{ds.file}</p>
              <p className="text-gray-400 text-sm">Rows: {ds.rows}</p>
              <p className="text-gray-400 text-sm mt-2">Columns: {ds.columns?.join(', ')}</p>
              {ds.is_placeholder && (
                <p className="text-amber-400/80 text-xs mt-3">{ds.note}</p>
              )}
            </div>
          ))}
        </div>

        <div className="glass-card p-5">
          <h2 className="text-white font-semibold mb-3">Recommended Public Data Sources</h2>
          <ul className="text-gray-400 text-sm space-y-2">
            <li>Weather: <span className="text-blue-400">OpenWeatherMap API</span> or IMD historical data</li>
            <li>Disease History: <span className="text-blue-400">NVBDCP / IDSP India</span> weekly reports</li>
            <li>Population: <span className="text-blue-400">Census India 2011</span> district-wise data</li>
            <li>Air Quality: <span className="text-blue-400">CPCB / OpenAQ</span> AQI datasets</li>
            <li>Water Quality: <span className="text-blue-400">CPCB water quality monitoring</span></li>
            <li>Flood: <span className="text-blue-400">NDMA / Bhuvan</span> flood hazard maps</li>
            <li>Healthcare: <span className="text-blue-400">NHM / HMIS</span> facility data</li>
          </ul>
        </div>
      </div>
    </Layout>
  )
}
