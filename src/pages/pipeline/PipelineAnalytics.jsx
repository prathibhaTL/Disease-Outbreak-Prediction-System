import { useEffect, useState } from 'react'
import Layout from '../../components/Layout'
import ml from '../../services/pipelineApi'
import { BarChart, Bar, LineChart, Line, ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'
import { Assessment } from '@mui/icons-material'

const COLORS = ['#3b82f6', '#ef4444', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#06b6d4']

export default function PipelineAnalytics() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    ml.analytics()
      .then(r => setData(r.data))
      .catch(e => setError(e.response?.data?.error || 'Run training first'))
  }, [])

  const ChartCard = ({ title, children }) => (
    <div className="glass-card p-5">
      <h3 className="text-sm font-medium text-gray-400 mb-4">{title}</h3>
      <ResponsiveContainer width="100%" height={250}>{children}</ResponsiveContainer>
    </div>
  )

  return (
    <Layout>
      <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Assessment className="text-blue-400" /> Pipeline Analytics
        </h1>

        {error && <div className="glass-card p-4 text-amber-400 text-sm">{error}</div>}

        {data && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <ChartCard title="Disease Trend (Total Cases)">
              <BarChart data={data.disease_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis dataKey="disease_name" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
                <Bar dataKey="total_cases" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ChartCard>

            <ChartCard title="Monthly Cases">
              <LineChart data={data.monthly_cases}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis dataKey="month" tick={{ fill: '#94a3b8' }} />
                <YAxis tick={{ fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
                <Line type="monotone" dataKey="cases" stroke="#10b981" strokeWidth={2} dot={false} />
              </LineChart>
            </ChartCard>

            <ChartCard title="Weather vs Disease (Temperature)">
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis dataKey="temperature" name="Temp" tick={{ fill: '#94a3b8' }} />
                <YAxis dataKey="cases" name="Cases" tick={{ fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
                <Scatter data={data.weather_vs_disease} fill="#f59e0b" />
              </ScatterChart>
            </ChartCard>

            <ChartCard title="AQI vs Disease">
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis dataKey="aqi" tick={{ fill: '#94a3b8' }} />
                <YAxis dataKey="cases" tick={{ fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
                <Scatter data={data.aqi_vs_disease} fill="#ef4444" />
              </ScatterChart>
            </ChartCard>

            <ChartCard title="Rainfall vs Disease">
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis dataKey="rainfall" tick={{ fill: '#94a3b8' }} />
                <YAxis dataKey="cases" tick={{ fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
                <Scatter data={data.rainfall_vs_disease} fill="#06b6d4" />
              </ScatterChart>
            </ChartCard>

            <ChartCard title="Population vs Disease">
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis dataKey="population" tick={{ fill: '#94a3b8' }} />
                <YAxis dataKey="cases" tick={{ fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
                <Scatter data={data.population_vs_disease} fill="#8b5cf6" />
              </ScatterChart>
            </ChartCard>
          </div>
        )}
      </div>
    </Layout>
  )
}
