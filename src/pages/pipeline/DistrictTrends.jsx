import { useEffect, useState } from 'react'
import Layout from '../../components/Layout'
import ml from '../../services/pipelineApi'
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { Timeline } from '@mui/icons-material'

const COLORS = ['#3b82f6', '#ef4444', '#10b981', '#f59e0b', '#8b5cf6']

export default function DistrictTrends() {
  const [chartData, setChartData] = useState([])
  const [districts, setDistricts] = useState([])

  useEffect(() => {
    ml.analytics().then(r => {
      const trends = r.data.district_trends || []
      const grouped = {}
      trends.forEach(row => {
        if (!grouped[row.district]) grouped[row.district] = []
        grouped[row.district].push({ month: row.month, cases: row.cases })
      })
      setDistricts(Object.keys(grouped))
      const months = [...new Set(trends.map(t => t.month))].sort()
      const combined = months.map(month => {
        const entry = { month }
        Object.keys(grouped).slice(0, 5).forEach(d => {
          const found = grouped[d].find(g => g.month === month)
          entry[d] = found ? found.cases : 0
        })
        return entry
      })
      setChartData(combined)
    }).catch(() => {})
  }, [])

  return (
    <Layout>
      <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Timeline className="text-blue-400" /> District Trends
        </h1>
        <p className="text-gray-400 text-sm">Monthly case trends across top districts</p>

        <div className="glass-card p-5">
          <ResponsiveContainer width="100%" height={400}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
              <XAxis dataKey="month" tick={{ fill: '#94a3b8' }} />
              <YAxis tick={{ fill: '#94a3b8' }} />
              <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
              <Legend />
              {districts.slice(0, 5).map((d, i) => (
                <Line key={d} type="monotone" dataKey={d} stroke={COLORS[i % COLORS.length]} strokeWidth={2} dot={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </Layout>
  )
}
