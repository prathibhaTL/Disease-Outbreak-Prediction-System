import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Layout from '../../components/Layout'
import { RiskBadge, GaugeChart } from '../../components/Shared'
import ml from '../../services/pipelineApi'
import { motion } from 'framer-motion'
import {
  LocationCity, Favorite, HealthAndSafety, HelpOutline,
  Download, CloudUpload, Public, WarningAmber, CheckCircle,
} from '@mui/icons-material'

const DEFAULT_FORM = {
  country: 'India',
  state: 'Karnataka',
  city: 'Bengaluru Urban',
  disease: 'All',
  month: new Date().getMonth() + 1,
}

function triggerBlobDownload(blob, filename) {
  const url = window.URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.URL.revokeObjectURL(url)
}

export default function CityPrediction() {
  const [form, setForm] = useState(DEFAULT_FORM)
  const [catalog, setCatalog] = useState({ diseases: [], countries: ['India'], states: [], districts: [] })
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [datasetInfo, setDatasetInfo] = useState(null)
  const [validationReport, setValidationReport] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [uploadMsg, setUploadMsg] = useState(null)

  const handleChange = (field, value) => setForm(prev => ({ ...prev, [field]: value }))

  const loadInitial = async () => {
    try {
      const [catRes, upRes] = await Promise.allSettled([
        ml.surveillanceCatalog(),
        ml.uploadedDataset(),
      ])
      if (catRes.status === 'fulfilled') setCatalog(catRes.value.data)
      if (upRes.status === 'fulfilled' && upRes.value.data?.uploaded) {
        setDatasetInfo(upRes.value.data)
        setValidationReport(upRes.value.data.validation_report || null)
      }
    } catch {
      // leave defaults
    }
  }

  useEffect(() => {
    loadInitial()
  }, [])

  const handleUpload = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    setUploadMsg(null)
    setError(null)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const res = await ml.uploadDataset(formData)
      setDatasetInfo(res.data.dataset)
      setValidationReport(res.data.validation_report || null)
      setUploadMsg(res.data.message)
      // Refresh catalog so new diseases/districts appear immediately
      const catRes = await ml.surveillanceCatalog()
      setCatalog(catRes.data)
    } catch (e) {
      setError(e.response?.data?.error || 'Dataset validation/upload failed.')
      if (e.response?.data?.validation_report) {
        setValidationReport(e.response.data.validation_report)
      }
    } finally {
      setUploading(false)
      event.target.value = ''
    }
  }

  const handlePredict = async () => {
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const payload = {
        country: form.country,
        state: form.state,
        city: form.city,
        district: form.city,
        disease: form.disease === 'All' ? null : form.disease,
        month: form.month,
      }
      const r = await ml.predictCity(payload)
      if (r.data && r.data.prediction) {
        setResult(r.data.prediction)
      } else {
        setError(r.data?.error || 'Unable to compute city prediction.')
      }
    } catch (e) {
      setError(e.response?.data?.error || 'City prediction request failed.')
    } finally {
      setLoading(false)
    }
  }

  const handleExportCsv = async () => {
    try {
      const params = {
        country: form.country || undefined,
        state: form.state || undefined,
        district: form.city || undefined,
        disease: form.disease !== 'All' ? form.disease : undefined,
      }
      const res = await ml.surveillanceExportCsv(params)
      triggerBlobDownload(res.data, `surveillance_${(form.city || form.country || 'report').toLowerCase().replace(/\s+/g, '_')}.csv`)
    } catch {
      setError('Failed to export CSV.')
    }
  }

  const handleSampleCsv = async () => {
    try {
      const res = await ml.surveillanceSampleCsv()
      triggerBlobDownload(res.data, 'surveillance_sample_verified_and_template.csv')
    } catch {
      setError('Failed to download sample CSV.')
    }
  }

  const districtOptions = (catalog.districts || []).filter(
    d => !form.state || d.state.toLowerCase() === form.state.toLowerCase()
  )

  return (
    <Layout>
      <div className="p-4 lg:p-6 max-w-6xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3 text-white">
            <LocationCity className="text-blue-400" />
            <div>
              <h1 className="text-2xl font-bold">City &amp; District Disease Prediction</h1>
              <p className="text-xs text-gray-400">
                Threshold-backed risk, separate clinical severity, baseline hotspot detection &amp; honest data confidence
              </p>
            </div>
          </div>
          <Link to="/surveillance"
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600/20 border border-blue-500/30 text-blue-300 text-sm font-medium hover:bg-blue-600/30 transition">
            <Public fontSize="small" /> Open Full Surveillance Dashboard
          </Link>
        </div>

        {/* Query Form */}
        <div className="glass-card p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <label className="text-xs font-medium text-gray-400">Country</label>
              <input list="country-list" value={form.country}
                onChange={e => handleChange('country', e.target.value)}
                className="w-full mt-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white text-sm" />
              <datalist id="country-list">
                {(catalog.countries || []).map(c => <option key={c} value={c} />)}
              </datalist>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-400">State / Province</label>
              <input list="state-list" value={form.state}
                onChange={e => handleChange('state', e.target.value)}
                placeholder="Optional (leave blank for country)"
                className="w-full mt-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white text-sm" />
              <datalist id="state-list">
                {(catalog.states || []).map(s => <option key={s} value={s} />)}
              </datalist>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-400">District / City</label>
              <input list="district-list" value={form.city}
                onChange={e => handleChange('city', e.target.value)}
                placeholder="Search any district..."
                className="w-full mt-1 bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-white text-sm" />
              <datalist id="district-list">
                {districtOptions.map(d => <option key={`${d.state}-${d.district}`} value={d.district} />)}
              </datalist>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-400">Disease</label>
              <select value={form.disease}
                onChange={e => handleChange('disease', e.target.value)}
                className="w-full mt-1 bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
                <option value="All">Auto (Highest Reported Disease)</option>
                {(catalog.diseases || []).map(d => (
                  <option key={d.name} value={d.name}>{d.name} ({d.records_available})</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
            <div>
              <label className="text-xs font-medium text-gray-400">Month</label>
              <select value={form.month}
                onChange={e => handleChange('month', Number(e.target.value))}
                className="w-full mt-1 bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
                {[...Array(12)].map((_, idx) => (
                  <option key={idx} value={idx + 1}>{new Date(0, idx).toLocaleString('en-US', { month: 'long' })}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="flex items-center justify-center gap-2 w-full py-2.5 rounded-lg bg-white/5 border border-white/10 text-white text-sm cursor-pointer hover:bg-white/10 transition">
                <CloudUpload fontSize="small" />
                <input type="file" accept=".csv" className="hidden" onChange={handleUpload} />
                {uploading ? 'Validating...' : 'Upload & Validate CSV'}
              </label>
            </div>
            <div className="flex gap-2">
              <button onClick={handleExportCsv}
                className="flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-lg bg-emerald-600/20 border border-emerald-500/30 text-emerald-300 text-xs font-semibold hover:bg-emerald-600/30 transition">
                <Download fontSize="small" /> Export CSV
              </button>
              <button onClick={handleSampleCsv}
                className="flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-lg bg-white/5 border border-white/10 text-gray-300 text-xs font-semibold hover:bg-white/10 transition">
                <Download fontSize="small" /> Sample CSV
              </button>
            </div>
            <div>
              <button onClick={handlePredict} disabled={loading}
                className="w-full py-2.5 rounded-lg gradient-primary text-white font-semibold text-sm disabled:opacity-50">
                {loading ? 'Analyzing...' : 'Predict Risk & Surveillance'}
              </button>
            </div>
          </div>

          {uploadMsg && (
            <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/20 p-3 text-xs text-emerald-200 flex items-center gap-2">
              <CheckCircle fontSize="small" /> {uploadMsg}
            </div>
          )}

          {datasetInfo && (
            <div className="text-xs text-gray-400 flex flex-wrap items-center gap-3">
              <span>Active CSV: <strong className="text-gray-200">{datasetInfo.rows}</strong> cleaned rows</span>
              {validationReport?.key_duplicates_merged > 0 && (
                <span className="text-amber-400">• {validationReport.key_duplicates_merged} duplicate keys merged</span>
              )}
              {validationReport?.synthetic_data_detected && (
                <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 font-medium">
                  ⚠ Synthetic/inconsistent population detected in uploaded CSV
                </span>
              )}
            </div>
          )}

          {error && (
            <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-4 text-sm text-red-200">
              {error}
            </div>
          )}
        </div>

        {/* Prediction Result */}
        {result && (
          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}
            className="glass-card p-6 space-y-6">

            {/* Geographic coverage / stale / synthetic notices */}
            {result.geographic_level !== 'district' && (
              <div className="rounded-xl bg-blue-500/10 border border-blue-500/30 p-3 text-sm text-blue-200 flex items-start gap-2">
                <WarningAmber className="text-blue-400 mt-0.5" fontSize="small" />
                <div>
                  <span className="font-semibold uppercase text-xs tracking-wide">Geographic Level: {result.geographic_level}</span>
                  <p className="text-xs mt-0.5">{result.geographic_coverage_note}</p>
                </div>
              </div>
            )}
            {result.is_stale && (
              <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-200 flex items-center gap-2">
                <WarningAmber className="text-amber-400" fontSize="small" />
                Outdated / stale report warning: latest report date is <strong>{result.report_date || 'unavailable'}</strong>.
              </div>
            )}
            {result.insufficient_data_reason && (
              <div className="rounded-xl bg-slate-700/40 border border-slate-500/40 p-3 text-xs text-slate-200">
                <strong>Insufficient Data Notice:</strong> {result.insufficient_data_reason}
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Summary */}
              <div className="space-y-3">
                <div className="flex items-center gap-2 text-xs text-gray-400 uppercase tracking-wide">
                  <Favorite className="text-emerald-400" fontSize="small" /> Surveillance Summary
                </div>
                <p className="text-white text-xl font-bold">
                  {[result.district, result.state, result.country].filter(Boolean).join(', ')}
                </p>
                <div className="flex flex-wrap gap-2 text-xs">
                  <span className="px-2.5 py-1 rounded-full bg-white/10 text-gray-200 font-medium">
                    Level: {result.geographic_level}
                  </span>
                  <span className="px-2.5 py-1 rounded-full bg-white/10 text-gray-200 font-medium">
                    Report: {result.report_date || 'N/A'}
                  </span>
                  {result.source_type === 'synthetic_demo' && (
                    <span className="px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-300 font-medium">
                      Synthetic / Demo CSV
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-3 pt-2 text-sm">
                  <div>
                    <p className="text-xs text-gray-400">Predicted / Selected Disease</p>
                    <p className="text-red-400 font-bold text-lg">{result.predicted_disease}</p>
                  </div>
                  <div>
                    <p className="text-xs text-gray-400">Risk Level (Incidence Threshold)</p>
                    <div className="mt-1"><RiskBadge level={result.risk_level} /></div>
                  </div>
                  <div>
                    <p className="text-xs text-gray-400">Clinical Severity (CFR / Indicators)</p>
                    <div className="mt-1"><RiskBadge level={result.severity} /></div>
                  </div>
                  <div>
                    <p className="text-xs text-gray-400">Hotspot Status (vs Baseline)</p>
                    <div className="mt-1"><RiskBadge level={result.hotspot_status} /></div>
                  </div>
                </div>

                <div className="pt-2 text-xs text-gray-400 space-y-1">
                  <p>Source: <strong className="text-gray-200">{result.source_name}</strong></p>
                  {result.source_url && result.source_url.startsWith('http') && (
                    <a href={result.source_url} target="_blank" rel="noreferrer" className="text-blue-400 underline break-all">
                      {result.source_url}
                    </a>
                  )}
                  <p>Model: {result.model_used} · Last updated: {result.last_updated}</p>
                </div>
              </div>

              {/* Metrics */}
              <div className="grid grid-cols-2 gap-3">
                <div className="glass-card p-4">
                  <p className="text-[11px] text-gray-400 uppercase">Reported Cases</p>
                  <p className="text-2xl font-bold text-white mt-1">
                    {result.reported_cases != null ? result.reported_cases.toLocaleString() : 'Insufficient data'}
                  </p>
                  {result.confirmed_cases != null && (
                    <p className="text-xs text-gray-400 mt-1">Confirmed: {result.confirmed_cases.toLocaleString()}</p>
                  )}
                </div>
                <div className="glass-card p-4">
                  <p className="text-[11px] text-gray-400 uppercase">Incidence / 100k</p>
                  <p className="text-2xl font-bold text-cyan-300 mt-1">
                    {result.incidence_per_100000 != null ? result.incidence_per_100000.toFixed(2) : 'N/A'}
                  </p>
                  <p className="text-xs text-gray-400 mt-1">
                    Deaths: {result.deaths != null ? result.deaths.toLocaleString() : 'N/A'}
                  </p>
                </div>
                <div className="glass-card p-4">
                  <p className="text-[11px] text-gray-400 uppercase">Top Diseases (by Cases)</p>
                  <ul className="mt-2 space-y-1 text-xs text-gray-300">
                    {result.top_diseases?.slice(0, 5).map(item => (
                      <li key={item.disease} className="flex justify-between gap-2">
                        <span>{item.disease}</span>
                        <span className="text-gray-400">
                          {item.count != null ? item.count.toLocaleString() : 'N/A'} ({item.share_pct ?? 0}%)
                        </span>
                      </li>
                    ))}
                    {(!result.top_diseases || result.top_diseases.length === 0) && (
                      <li className="text-gray-500">No records</li>
                    )}
                  </ul>
                </div>
                <div className="glass-card p-4">
                  <p className="text-[11px] text-gray-400 uppercase">Preventive Advice</p>
                  <ul className="mt-2 space-y-1 text-xs text-gray-300">
                    {result.prevention?.slice(0, 4).map((tip, idx) => (
                      <li key={idx}>• {tip}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>

            {/* Separate Gauges: Outbreak Risk Probability vs Data Confidence */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="glass-card p-4 flex flex-col items-center">
                {result.outbreak_probability != null ? (
                  <GaugeChart value={result.outbreak_probability / 100} label="Disease Risk Score" />
                ) : (
                  <div className="py-8 text-center">
                    <RiskBadge level="Insufficient data" />
                    <p className="text-xs text-gray-400 mt-2">Disease Risk Score</p>
                  </div>
                )}
                <p className="text-[11px] text-gray-500 text-center mt-1">Based on incidence thresholds &amp; baseline surge</p>
              </div>
              <div className="glass-card p-4 flex flex-col items-center">
                <GaugeChart value={(result.model_confidence || 0) / 100} label="Data / Model Confidence" />
                <p className="text-[11px] text-gray-500 text-center mt-1">
                  Separate from risk &amp; severity (source, completeness, freshness)
                </p>
              </div>
              <div className="glass-card p-4 flex flex-col items-center justify-center text-center">
                <p className="text-xs text-gray-400 uppercase mb-2">Clinical Severity</p>
                <RiskBadge level={result.severity} />
                <p className="mt-2 text-xs text-gray-400">{result.severity_reason}</p>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="glass-card p-4">
                <div className="flex items-center gap-2 mb-3 text-xs text-gray-400 uppercase tracking-wide">
                  <HealthAndSafety fontSize="small" /> Assessment Explanations
                </div>
                <ul className="space-y-1.5 text-xs text-gray-300">
                  {result.explanation?.map((line, idx) => (
                    <li key={idx}>• {line}</li>
                  ))}
                </ul>
              </div>
              <div className="glass-card p-4">
                <div className="flex items-center gap-2 mb-3 text-xs text-gray-400 uppercase tracking-wide">
                  <HelpOutline fontSize="small" /> Separation of Metrics
                </div>
                <p className="text-xs text-gray-300 leading-relaxed">
                  <strong>Risk Level</strong> measures population transmission burden (incidence per 100,000 vs disease-specific thresholds).{' '}
                  <strong>Clinical Severity</strong> measures fatality/clinical impact separately.{' '}
                  <strong>Hotspot Status</strong> compares recent cases against historical baseline.{' '}
                  <strong>Confidence</strong> reflects only data reliability, geographic specificity, completeness, and freshness — never disease danger.
                </p>
              </div>
            </div>
          </motion.div>
        )}
      </div>
    </Layout>
  )
}
