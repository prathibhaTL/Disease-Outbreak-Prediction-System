import { useEffect, useState } from 'react'
import Layout from '../../components/Layout'
import ml from '../../services/pipelineApi'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'
import { Psychology } from '@mui/icons-material'

export default function ModelPerformance() {
  const [metrics, setMetrics] = useState(null)
  const [importance, setImportance] = useState(null)
  const [activeModel, setActiveModel] = useState('disease')

  useEffect(() => {
    ml.modelInfo().then(r => setMetrics(r.data.metrics)).catch(() => {})
    ml.featureImportance().then(r => setImportance(r.data.feature_importance)).catch(() => {})
  }, [])

  const modelNames = metrics ? Object.keys(metrics) : []
  const impData = importance?.[activeModel]?.slice(0, 12) || []

  return (
    <Layout>
      <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Psychology className="text-blue-400" /> Model Performance
        </h1>

        {!metrics && (
          <div className="glass-card p-4 text-amber-400 text-sm">
            No trained models found. Run: python training/train_model.py
          </div>
        )}

        {metrics && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {modelNames.map(name => (
              <div key={name} className="glass-card p-5 cursor-pointer hover:border-blue-500/30"
                onClick={() => setActiveModel(name)}>
                <h3 className="text-white font-semibold capitalize">{name} Model</h3>
                <div className="mt-3 space-y-1 text-sm">
                  <p className="text-gray-400">Accuracy: <span className="text-white">{metrics[name].accuracy}</span></p>
                  <p className="text-gray-400">F1: <span className="text-white">{metrics[name].f1_score}</span></p>
                  <p className="text-gray-400">Precision: <span className="text-white">{metrics[name].precision}</span></p>
                  <p className="text-gray-400">Recall: <span className="text-white">{metrics[name].recall}</span></p>
                  {metrics[name].roc_auc && (
                    <p className="text-gray-400">ROC-AUC: <span className="text-white">{metrics[name].roc_auc}</span></p>
                  )}
                  <p className="text-gray-400">CV F1: <span className="text-emerald-400">{metrics[name].cv_f1_weighted}</span></p>
                </div>
              </div>
            ))}
          </div>
        )}

        {impData.length > 0 && (
          <div className="glass-card p-5">
            <h2 className="text-lg font-semibold text-white mb-4 capitalize">
              Feature Importance — {activeModel} Model
            </h2>
            <ResponsiveContainer width="100%" height={350}>
              <BarChart data={impData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis type="number" tick={{ fill: '#94a3b8' }} />
                <YAxis dataKey="feature" type="category" width={160} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <Tooltip contentStyle={{ background: '#1e293b', border: 'none' }} />
                <Bar dataKey="importance" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </Layout>
  )
}
