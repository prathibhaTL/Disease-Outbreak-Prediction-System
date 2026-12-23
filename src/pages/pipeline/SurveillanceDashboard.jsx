import { useEffect, useState, useCallback } from 'react'
import Layout from '../../components/Layout'
import { RiskBadge } from '../../components/Shared'
import ml from '../../services/pipelineApi'
import { MapContainer, TileLayer, CircleMarker, Popup, Tooltip as MapTooltip } from 'react-leaflet'
import {
  ResponsiveContainer, LineChart, Line, BarChart, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, Cell,
} from 'recharts'
import {
  Public, Search, Refresh, Download, CloudUpload,
  WarningAmber, CheckCircle, ErrorOutline, FilterList,
} from '@mui/icons-material'

const RISK_COLORS = {
  'Low': '#10b981',
  'Moderate': '#f59e0b',
  'High': '#f97316',
  'Very High': '#ef4444',
  'Insufficient data': '#94a3b8',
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

export default function SurveillanceDashboard() {
  const [catalog, setCatalog] = useState({ diseases: [], countries: [], states: [], districts: [], sources_status: [] })
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [banner, setBanner] = useState(null)
  const [error, setError] = useState(null)

  const [filters, setFilters] = useState({
    q: '',
    country: 'All',
    state: 'All',
    district: 'All',
    disease: 'All',
    geographic_level: 'All',
    risk_level: 'All',
    hotspot_status: 'All',
    source: 'All',
  })

  const updateFilter = (key, val) => setFilters(prev => ({ ...prev, [key]: val }))

  const buildParams = useCallback(() => {
    const p = {}
    Object.entries(filters).forEach(([k, v]) => {
      if (v && v !== 'All') p[k] = v
    })
    return p
  }, [filters])

  const loadCatalog = useCallback(async () => {
    try {
      const r = await ml.surveillanceCatalog()
      setCatalog(r.data)
    } catch {
      // handled in records load
    }
  }, [])

  const loadRecords = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = { ...buildParams(), limit: 150 }
      const r = await ml.surveillanceRecords(params)
      setData(r.data)
    } catch (e) {
      setError(e.response?.data?.error || 'Failed to load surveillance data.')
    } finally {
      setLoading(false)
    }
  }, [buildParams])

  useEffect(() => {
    loadCatalog()
  }, [loadCatalog])

  useEffect(() => {
    const timer = setTimeout(() => { loadRecords() }, 180)
    return () => clearTimeout(timer)
  }, [loadRecords])

  const handleRefreshOfficial = async () => {
    setRefreshing(true)
    setBanner(null)
    try {
      const r = await ml.surveillanceRefresh()
      setBanner({ type: 'ok', text: `Live feeds refreshed: ${r.data.records_fetched} verified official records (${r.data.fetched_at}).` })
      await loadCatalog()
      await loadRecords()
    } catch {
      setBanner({ type: 'err', text: 'Official API refresh failed; showing cached/local records.' })
    } finally {
      setRefreshing(false)
    }
  }

  const handleExportCsv = async () => {
    try {
      const res = await ml.surveillanceExportCsv(buildParams())
      const tag = filters.disease !== 'All' ? filters.disease.toLowerCase().replace(/\s+/g, '_') : 'all_diseases'
      triggerBlobDownload(res.data, `surveillance_${tag}.csv`)
      setBanner({ type: 'ok', text: 'Exported 19-column canonical surveillance CSV.' })
    } catch {
      setBanner({ type: 'err', text: 'CSV export failed.' })
    }
  }

  const handleSampleCsv = async () => {
    try {
      const res = await ml.surveillanceSampleCsv()
      triggerBlobDownload(res.data, 'surveillance_sample_verified_and_template.csv')
      setBanner({ type: 'ok', text: 'Downloaded sample CSV (verified official rows + clearly labeled synthetic district examples).' })
    } catch {
      setBanner({ type: 'err', text: 'Sample CSV download failed.' })
    }
  }

  const handleUploadCsv = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    setBanner(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const r = await ml.uploadDataset(fd)
      setBanner({ type: 'ok', text: r.data.message })
      await loadCatalog()
      await loadRecords()
    } catch (err) {
      setBanner({ type: 'err', text: err.response?.data?.error || 'CSV upload validation failed.' })
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const filteredDistricts = (catalog.districts || []).filter(
    d => filters.state === 'All' || d.state === filters.state
  )

  const summary = data?.summary || {}
  const sourcesStatus = data?.sources_status || catalog.sources_status || []
  const valReports = data?.validation_reports || []

  return (
    <Layout>
      <div className="p-4 lg:p-6 max-w-[1440px] mx-auto space-y-6">
        {/* Header & Actions */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white flex items-center gap-2">
              <Public className="text-blue-400" /> Global &amp; District Disease Surveillance
            </h1>
            <p className="text-xs text-gray-400 mt-1">
              WHO GHO + disease.sh official feeds &amp; validated district CSVs · Last updated: {data?.last_updated || 'Loading...'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={handleRefreshOfficial} disabled={refreshing}
              className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-blue-600/20 border border-blue-500/30 text-blue-300 text-xs font-semibold hover:bg-blue-600/30 disabled:opacity-50">
              <Refresh fontSize="small" className={refreshing ? 'animate-spin' : ''} />
              {refreshing ? 'Refreshing...' : 'Refresh Live Sources'}
            </button>
            <label className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-gray-200 text-xs font-semibold cursor-pointer hover:bg-white/10">
              <CloudUpload fontSize="small" />
              <input type="file" accept=".csv" className="hidden" onChange={handleUploadCsv} />
              {uploading ? 'Validating...' : 'Upload CSV'}
            </label>
            <button onClick={handleExportCsv}
              className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600/20 border border-emerald-500/30 text-emerald-300 text-xs font-semibold hover:bg-emerald-600/30">
              <Download fontSize="small" /> Download CSV (19 cols)
            </button>
            <button onClick={handleSampleCsv}
              className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-gray-300 text-xs font-semibold hover:bg-white/10">
              <Download fontSize="small" /> Sample CSV
            </button>
          </div>
        </div>

        {banner && (
          <div className={`rounded-xl p-3 text-xs flex items-center gap-2 border ${banner.type === 'ok'
            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
            : 'bg-red-500/10 border-red-500/30 text-red-200'}`}>
            {banner.type === 'ok' ? <CheckCircle fontSize="small" /> : <ErrorOutline fontSize="small" />}
            {banner.text}
          </div>
        )}

        {/* Search & Filter Panel */}
        <div className="glass-card p-5 space-y-4">
          <div className="flex items-center gap-2 text-xs text-gray-400 uppercase tracking-wide">
            <FilterList fontSize="small" /> Search &amp; Filters
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-3">
            <div className="relative md:col-span-2 lg:col-span-1">
              <Search className="absolute left-3 top-2.5 text-gray-500" fontSize="small" />
              <input type="text" value={filters.q} onChange={e => updateFilter('q', e.target.value)}
                placeholder="Search disease, district, source..."
                className="w-full bg-white/5 border border-white/10 rounded-lg pl-9 pr-3 py-2 text-white text-sm" />
            </div>
            <select value={filters.disease} onChange={e => updateFilter('disease', e.target.value)}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All Diseases ({catalog.diseases.length})</option>
              {catalog.diseases.map(d => (
                <option key={d.name} value={d.name}>{d.name} ({d.records_available})</option>
              ))}
            </select>
            <select value={filters.country} onChange={e => updateFilter('country', e.target.value)}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All Countries</option>
              {catalog.countries.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
            <select value={filters.state} onChange={e => { updateFilter('state', e.target.value); updateFilter('district', 'All') }}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All States / Provinces</option>
              {catalog.states.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
            <select value={filters.district} onChange={e => updateFilter('district', e.target.value)}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All Districts ({filteredDistricts.length})</option>
              {filteredDistricts.map(d => (
                <option key={`${d.state}-${d.district}`} value={d.district}>{d.district}</option>
              ))}
            </select>
            <select value={filters.geographic_level} onChange={e => updateFilter('geographic_level', e.target.value)}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All Geographic Levels</option>
              <option value="district">District-level</option>
              <option value="state">State-level</option>
              <option value="country">Country-level</option>
            </select>
            <select value={filters.risk_level} onChange={e => updateFilter('risk_level', e.target.value)}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All Risk Levels</option>
              <option value="Low">Low</option>
              <option value="Moderate">Moderate</option>
              <option value="High">High</option>
              <option value="Very High">Very High</option>
              <option value="Insufficient data">Insufficient data</option>
            </select>
            <select value={filters.hotspot_status} onChange={e => updateFilter('hotspot_status', e.target.value)}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All Hotspot Statuses</option>
              <option value="Active">Active</option>
              <option value="Emerging">Emerging</option>
              <option value="No active hotspot">No active hotspot</option>
              <option value="Insufficient data">Insufficient data</option>
            </select>
            <select value={filters.source} onChange={e => updateFilter('source', e.target.value)}
              className="bg-slate-800 border border-white/10 rounded-lg px-3 py-2 text-white text-sm">
              <option value="All">All Sources</option>
              <option value="official">Official APIs Only (WHO / disease.sh)</option>
              <option value="uploaded">Uploaded / Local CSVs Only</option>
            </select>
            <button onClick={() => setFilters({
              q: '', country: 'All', state: 'All', district: 'All', disease: 'All',
              geographic_level: 'All', risk_level: 'All', hotspot_status: 'All', source: 'All',
            })} className="bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-gray-300 text-xs font-semibold hover:bg-white/10">
              Reset Filters
            </button>
          </div>
        </div>

        {/* KPI Strip */}
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            { label: 'Matching Records', val: summary.total_records ?? 0, color: 'text-white' },
            { label: 'Diseases Tracked', val: summary.diseases_count ?? 0, color: 'text-blue-400' },
            { label: 'Active Hotspots', val: summary.active_hotspots ?? 0, color: 'text-red-400' },
            { label: 'Emerging Hotspots', val: summary.emerging_hotspots ?? 0, color: 'text-amber-400' },
            { label: 'High / Very High Risk', val: summary.high_very_high ?? 0, color: 'text-orange-400' },
            { label: 'Insufficient / Stale', val: `${summary.insufficient_data ?? 0} / ${summary.stale_records ?? 0}`, color: 'text-slate-300' },
          ].map(k => (
            <div key={k.label} className="glass-card p-4">
              <p className="text-[11px] uppercase tracking-wider text-gray-400">{k.label}</p>
              <p className={`text-2xl font-bold mt-1 ${k.color}`}>{k.val}</p>
            </div>
          ))}
        </div>

        {error && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/30 p-4 text-sm text-red-200">{error}</div>
        )}
        {data?.insufficient_data_reason && (
          <div className="rounded-xl bg-slate-700/40 border border-slate-500/40 p-4 text-sm text-slate-200 flex items-center gap-2">
            <WarningAmber className="text-amber-400" />
            {data.insufficient_data_reason}
          </div>
        )}

        {/* Map + Charts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Colorful Hotspot Map */}
          <div className="glass-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Geographic Hotspot Map</h3>
              <span className="text-[11px] text-gray-400">{data?.map_markers?.length || 0} mapped locations</span>
            </div>
            <div className="h-[340px] rounded-xl overflow-hidden border border-white/10">
              <MapContainer center={[16.5, 76.5]} zoom={5} className="h-full w-full" style={{ background: '#aad3df' }}>
                <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  attribution='&copy; OpenStreetMap contributors' />
                {(data?.map_markers || []).map((m, i) => {
                  const col = RISK_COLORS[m.risk_level] || '#94a3b8'
                  const radius = m.hotspot_status === 'Active' ? 12 : m.hotspot_status === 'Emerging' ? 10 : 8
                  return (
                    <CircleMarker key={`${m.country}-${m.district}-${m.disease}-${i}`}
                      center={[m.lat, m.lon]} radius={radius}
                      pathOptions={{ color: '#fff', weight: 1.5, fillColor: col, fillOpacity: 0.85 }}>
                      <MapTooltip>
                        <span className="text-xs font-semibold">
                          {[m.district, m.state, m.country].filter(Boolean).join(', ')} — {m.disease} ({m.risk_level})
                        </span>
                      </MapTooltip>
                      <Popup>
                        <div className="text-xs space-y-1 min-w-[180px]">
                          <div className="font-bold text-gray-900">{[m.district, m.state, m.country].filter(Boolean).join(', ')}</div>
                          <div><b>Level:</b> {m.geographic_level}</div>
                          <div><b>Disease:</b> {m.disease}</div>
                          <div><b>Cases:</b> {m.reported_cases != null ? m.reported_cases.toLocaleString() : 'Insufficient data'}</div>
                          <div><b>Incidence/100k:</b> {m.incidence_per_100000 != null ? m.incidence_per_100000.toFixed(2) : 'N/A'}</div>
                          <div><b>Risk:</b> {m.risk_level} | <b>Severity:</b> {m.severity}</div>
                          <div><b>Hotspot:</b> {m.hotspot_status}</div>
                          <div><b>Confidence:</b> {m.model_confidence}%</div>
                          <div><b>Date:</b> {m.report_date || 'N/A'}</div>
                          <div className="text-[10px] text-gray-600">{m.source_name}</div>
                        </div>
                      </Popup>
                    </CircleMarker>
                  )
                })}
              </MapContainer>
            </div>
            <div className="flex flex-wrap gap-3 text-[11px] text-gray-400">
              {Object.entries(RISK_COLORS).map(([k, v]) => (
                <span key={k} className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: v }} /> {k}
                </span>
              ))}
            </div>
          </div>

          {/* Trends */}
          <div className="glass-card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">Reported &amp; Confirmed Cases Trend</h3>
            <div className="h-[340px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data?.trends || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="period" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip contentStyle={{ background: '#1e293b', border: '1px solid #334155' }} />
                  <Legend />
                  <Line type="monotone" dataKey="reported_cases" name="Reported Cases" stroke="#3b82f6" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="confirmed_cases" name="Confirmed Cases" stroke="#10b981" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="deaths" name="Deaths" stroke="#ef4444" strokeWidth={1.5} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Disease Comparison */}
          <div className="glass-card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">Disease Burden Comparison (Reported Cases)</h3>
            <div className="h-[260px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.disease_comparison || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="disease" tick={{ fill: '#94a3b8', fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={55} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip contentStyle={{ background: '#1e293b', border: '1px solid #334155' }} />
                  <Bar dataKey="reported_cases" name="Reported Cases" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Risk Distribution */}
          <div className="glass-card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">Risk Level Distribution</h3>
            <div className="h-[260px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.risk_distribution || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="risk_level" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <Tooltip contentStyle={{ background: '#1e293b', border: '1px solid #334155' }} />
                  <Bar dataKey="count" name="Records" radius={[4, 4, 0, 0]}>
                    {(data?.risk_distribution || []).map((entry, idx) => (
                      <Cell key={idx} fill={RISK_COLORS[entry.risk_level] || '#94a3b8'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Searchable Surveillance Table */}
        <div className="glass-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Surveillance Records</h3>
            <span className="text-xs text-gray-400">
              Showing {data?.records?.length || 0} of {summary.total_records ?? 0} matching records
            </span>
          </div>
          {loading ? (
            <div className="py-12 text-center text-gray-400 text-sm">Loading surveillance records...</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-gray-400 border-b border-white/10 uppercase">
                  <tr>
                    <th className="py-2 pr-3">Location</th>
                    <th className="py-2 pr-3">Level</th>
                    <th className="py-2 pr-3">Disease</th>
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 pr-3">Reported</th>
                    <th className="py-2 pr-3">Inc/100k</th>
                    <th className="py-2 pr-3">Risk</th>
                    <th className="py-2 pr-3">Severity</th>
                    <th className="py-2 pr-3">Hotspot</th>
                    <th className="py-2 pr-3">Conf.</th>
                    <th className="py-2 pr-3">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 text-gray-200">
                  {(data?.records || []).slice(0, 80).map((r, i) => (
                    <tr key={i} className="hover:bg-white/5">
                      <td className="py-2 pr-3 whitespace-nowrap">
                        {[r.district, r.state, r.country].filter(Boolean).join(', ')}
                      </td>
                      <td className="py-2 pr-3">
                        <span className="px-2 py-0.5 rounded bg-white/10 text-[10px] uppercase">{r.geographic_level}</span>
                      </td>
                      <td className="py-2 pr-3 font-medium text-white">{r.disease}</td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        {r.report_date || 'N/A'}
                        {r.is_stale && <span className="ml-1 text-[10px] text-amber-400" title="Outdated report">⚠</span>}
                      </td>
                      <td className="py-2 pr-3">{r.reported_cases != null ? r.reported_cases.toLocaleString() : 'N/A'}</td>
                      <td className="py-2 pr-3">{r.incidence_per_100000 != null ? r.incidence_per_100000.toFixed(2) : 'N/A'}</td>
                      <td className="py-2 pr-3"><RiskBadge level={r.risk_level} /></td>
                      <td className="py-2 pr-3"><RiskBadge level={r.severity} /></td>
                      <td className="py-2 pr-3"><RiskBadge level={r.hotspot_status} /></td>
                      <td className="py-2 pr-3">{r.model_confidence}%</td>
                      <td className="py-2 pr-3 max-w-[180px] truncate">
                        {r.source_url && r.source_url.startsWith('http') ? (
                          <a href={r.source_url} target="_blank" rel="noreferrer" className="text-blue-400 underline">{r.source_name}</a>
                        ) : (
                          <span className={r.source_type === 'synthetic_demo' ? 'text-amber-300' : 'text-gray-300'}>
                            {r.source_name}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Source Status & Validation Reports */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="glass-card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">Official &amp; Local Data Sources</h3>
            <div className="space-y-2 text-xs">
              {sourcesStatus.map((s, i) => (
                <div key={i} className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-white/5">
                  <div className="min-w-0">
                    <p className="text-white font-medium truncate">{s.source} <span className="text-gray-400">({s.disease})</span></p>
                    {s.error && <p className="text-[11px] text-amber-300 truncate">{s.error}</p>}
                  </div>
                  <div className="text-right whitespace-nowrap">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                      s.status === 'ok' ? 'bg-emerald-500/20 text-emerald-300'
                        : s.status === 'synthetic_warning' ? 'bg-amber-500/20 text-amber-300'
                          : s.status === 'no_data' ? 'bg-slate-600/40 text-slate-300'
                            : 'bg-red-500/20 text-red-300'
                    }`}>{s.status}</span>
                    <p className="text-[10px] text-gray-400 mt-0.5">{s.records} rows {s.latest_year ? `· ${s.latest_year}` : ''}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="glass-card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">CSV Validation &amp; Preprocessing Reports</h3>
            <div className="space-y-3 text-xs">
              {valReports.length === 0 && <p className="text-gray-500">No local CSV datasets loaded.</p>}
              {valReports.map((rep, i) => (
                <div key={i} className="p-3 rounded-lg bg-white/5 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">{rep.source_name}</span>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                      rep.synthetic_data_detected || rep.source_type === 'synthetic_demo'
                        ? 'bg-amber-500/20 text-amber-300'
                        : 'bg-emerald-500/20 text-emerald-300'
                    }`}>
                      {rep.source_type}
                    </span>
                  </div>
                  <p className="text-gray-300">
                    Rows: {rep.rows_input} → <strong>{rep.rows_after_cleaning}</strong> cleaned · Exact dups removed: {rep.exact_duplicates_removed} · Key dups merged: {rep.key_duplicates_merged} · Stale: {rep.stale_records}
                  </p>
                  <p className="text-gray-400">
                    Date range: {rep.date_range?.min || 'N/A'} → {rep.date_range?.max || 'N/A'} · Diseases: {rep.diseases_found?.join(', ')}
                  </p>
                  {rep.warnings?.length > 0 && (
                    <ul className="text-amber-300 space-y-0.5">
                      {rep.warnings.map((w, j) => <li key={j}>⚠ {w}</li>)}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </Layout>
  )
}
