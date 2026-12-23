import { useEffect, useState } from 'react'
import Layout from '../../components/Layout'
import { RiskBadge, GaugeChart } from '../../components/Shared'
import ml from '../../services/pipelineApi'
import { motion } from 'framer-motion'
import { Science } from '@mui/icons-material'

const DEFAULTS = {
  temperature: 31, humidity: 74, rainfall: 120, aqi: 145,
  population: 10500000, water_quality: 78, flood_risk: 0.3, healthcare_index: 82
}

export default function PipelinePrediction() {
  const [districts, setDistricts] = useState([])
  const [form, setForm] = useState({ district: 'Bangalore Urban', ...DEFAULTS })
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    ml.districts().then(r => setDistricts(r.data.districts || [])).catch(() => {})
  }, [])

  const handleChange = (field, value) => setForm(prev => ({ ...prev, [field]: value }))

  const handlePredict = async () => {
    setLoading(true)
    try {
      // Use the full pipeline: fetch live weather/aqi, merge datasets and predict
      const sel = districts.find(d => d.district === form.district) || {}
      const payload = { district: form.district, state: sel.state }
      const r = await ml.predictFull(payload)
      setResult(r.data.prediction)
    } catch (e) {
      setResult(null)
    } finally {
      setLoading(false)
    }
  }

  const fields = [
    { key: 'temperature', label: 'Temperature (°C)', type: 'number' },
    { key: 'humidity', label: 'Humidity (%)', type: 'number' },
    { key: 'rainfall', label: 'Rainfall (mm)', type: 'number' },
    { key: 'aqi', label: 'AQI', type: 'number' },
    { key: 'population', label: 'Population', type: 'number' },
    { key: 'water_quality', label: 'Water Quality Index', type: 'number' },
    { key: 'flood_risk', label: 'Flood Risk (0-1)', type: 'number', step: '0.01' },
    { key: 'healthcare_index', label: 'Healthcare Index', type: 'number' },
  ]

  return (
    <Layout>
      <div className="p-6 lg:p-8 max-w-5xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Science className="text-blue-400" /> Disease Prediction
        </h1>

        <div className="glass-card p-6 space-y-4">
          <div>
            <label className="text-sm text-gray-400">District</label>
            <select value={form.district} onChange={e => handleChange('district', e.target.value)}
              className="w-full mt-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white">
              {districts.map(d => <option key={d.district} value={d.district}>{d.district}, {d.state}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {fields.map(f => (
              <div key={f.key}>
                <label className="text-sm text-gray-400">{f.label}</label>
                <input type={f.type} step={f.step || '1'} value={form[f.key]}
                  onChange={e => handleChange(f.key, parseFloat(e.target.value) || 0)}
                  className="w-full mt-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white" />
              </div>
            ))}
          </div>
          <button onClick={handlePredict} disabled={loading}
            className="w-full py-3 rounded-lg gradient-primary text-white font-semibold disabled:opacity-50">
            {loading ? 'Predicting...' : 'Predict Outbreak Risk'}
          </button>
        </div>

        {result && (
          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}
            className="glass-card p-6 grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-3">
              <h2 className="text-lg font-semibold text-white">Prediction Results</h2>
              <p className="text-gray-400">District: <span className="text-white">{result.district}</span></p>
              <p className="text-gray-400">Disease: <span className="text-red-400 font-bold text-xl">{result.predicted_disease}</span></p>
              <p className="text-gray-400">Risk Level: <RiskBadge level={result.risk_level} /></p>
              <p className="text-gray-400">Severity: <span className="text-amber-400 font-semibold">{result.severity}</span></p>
              <p className="text-gray-400">Hotspot: <span className={result.hotspot ? 'text-red-400' : 'text-green-400'}>{result.hotspot ? 'Active Hotspot' : 'Not a Hotspot'}</span></p>
            </div>
            <div className="flex flex-col items-center gap-4">
              <GaugeChart value={result.outbreak_probability / 100} label="Outbreak Probability" />
              <GaugeChart value={result.confidence / 100} label="Confidence Score" />
              <p className="text-xs text-gray-500">Model: {result.model_used}</p>
            </div>
          </motion.div>
        )}
      </div>
    </Layout>
  )
}
