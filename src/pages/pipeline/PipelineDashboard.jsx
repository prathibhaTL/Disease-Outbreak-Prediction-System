import { useEffect, useState } from 'react'
import Layout from '../../components/Layout'
import { StatCard, RiskBadge, GaugeChart } from '../../components/Shared'
import ml from '../../services/pipelineApi'
import { motion } from 'framer-motion'
import {
  Coronavirus, Warning, LocationOn, Cloud, Air, WaterDrop,
  Flood, LocalHospital, Science
} from '@mui/icons-material'

export default function PipelineDashboard() {
  const [district, setDistrict] = useState('Bangalore Urban')
  const [districts, setDistricts] = useState([])
  const [prediction, setPrediction] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    ml.districts().then(r => setDistricts(r.data.districts || [])).catch(() => {})
    ml.predict({
      district: 'Bangalore Urban', temperature: 31, humidity: 74, rainfall: 120,
      aqi: 145, population: 10500000, water_quality: 78, flood_risk: 0.3, healthcare_index: 82
    }).then(r => setPrediction(r.data)).catch(() => {}).finally(() => setLoading(false))
  }, [])

  const refresh = async () => {
    setLoading(true)
    try {
      const r = await ml.predict({
        district, temperature: 31, humidity: 74, rainfall: 120,
        aqi: 145, population: 10500000, water_quality: 78, flood_risk: 0.3, healthcare_index: 82
      })
      setPrediction(r.data)
    } finally {
      setLoading(false)
    }
  }

  return (
    <Layout>
      <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white flex items-center gap-2">
              <Science className="text-blue-400" /> ML Pipeline Dashboard
            </h1>
            <p className="text-gray-400 text-sm mt-1">XGBoost disease outbreak monitoring</p>
          </div>
          <div className="flex gap-2">
            <select value={district} onChange={e => setDistrict(e.target.value)}
              className="bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              {districts.map(d => <option key={d.district} value={d.district}>{d.district}</option>)}
            </select>
            <button onClick={refresh} className="px-4 py-2 rounded-lg gradient-primary text-white text-sm font-medium">
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <div className="flex justify-center py-20">
            <div className="animate-spin h-10 w-10 border-4 border-blue-500 rounded-full border-t-transparent" />
          </div>
        ) : prediction && (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              <StatCard icon={<Coronavirus />} label="Predicted Disease" value={prediction.predicted_disease} color="red" />
              <StatCard icon={<Warning />} label="Outbreak Probability" value={prediction.outbreak_probability} suffix="%" color="yellow" />
              <div className="glass-card p-5 flex flex-col items-center justify-center">
                <p className="text-xs uppercase tracking-wider text-gray-500 mb-2">Risk Level</p>
                <RiskBadge level={prediction.risk_level} />
              </div>
              <StatCard icon={<LocationOn />} label="Hotspot Status" value={prediction.hotspot ? 'Active' : 'Clear'} color={prediction.hotspot ? 'red' : 'green'} />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <motion.div className="glass-card p-5" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <div className="flex items-center gap-2 mb-3"><Cloud className="text-cyan-400" /><span className="text-sm text-gray-400">Weather Summary</span></div>
                <p className="text-white text-lg font-semibold">31°C · 74% humidity · 120mm rain</p>
              </motion.div>
              <motion.div className="glass-card p-5 flex flex-col items-center" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <div className="flex items-center gap-2 mb-2 self-start"><Air className="text-orange-400" /><span className="text-sm text-gray-400">AQI</span></div>
                <GaugeChart value={145 / 300} label="Air Quality Index" size={100} />
                <p className="text-white font-bold mt-1">145 — Moderate</p>
              </motion.div>
              <motion.div className="glass-card p-5 flex flex-col items-center" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <div className="flex items-center gap-2 mb-2 self-start"><WaterDrop className="text-blue-400" /><span className="text-sm text-gray-400">Water Quality</span></div>
                <GaugeChart value={0.78} label="Water Quality Index" size={100} />
                <p className="text-white font-bold mt-1">78 / 100</p>
              </motion.div>
              <motion.div className="glass-card p-5 flex flex-col items-center" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <div className="flex items-center gap-2 mb-2 self-start"><Flood className="text-indigo-400" /><span className="text-sm text-gray-400">Flood Risk</span></div>
                <GaugeChart value={0.3} label="Flood Risk Score" size={100} />
                <p className="text-white font-bold mt-1">30% — Low-Moderate</p>
              </motion.div>
              <motion.div className="glass-card p-5 flex flex-col items-center" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <div className="flex items-center gap-2 mb-2 self-start"><LocalHospital className="text-emerald-400" /><span className="text-sm text-gray-400">Healthcare Index</span></div>
                <GaugeChart value={0.82} label="Healthcare Availability" size={100} />
                <p className="text-white font-bold mt-1">82 / 100</p>
              </motion.div>
              <motion.div className="glass-card p-5" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <p className="text-xs uppercase tracking-wider text-gray-500 mb-2">Severity & Confidence</p>
                <p className="text-white text-xl font-bold">{prediction.severity}</p>
                <p className="text-gray-400 text-sm mt-1">Confidence: {prediction.confidence}% · Model: {prediction.model_used}</p>
              </motion.div>
            </div>
          </>
        )}
      </div>
    </Layout>
  )
}
