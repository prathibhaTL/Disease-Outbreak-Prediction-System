import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import Login from './pages/Login'
import Register from './pages/Register'
import UserDashboard from './pages/UserDashboard'
import AdminDashboard from './pages/AdminDashboard'
import DataSources from './pages/DataSources'
import HealthFood from './pages/HealthFood'
import MyOrders from './pages/MyOrders'
import Architecture from './pages/Architecture'
import Documentation from './pages/Documentation'
import PipelineDashboard from './pages/pipeline/PipelineDashboard'
import PipelinePrediction from './pages/pipeline/PipelinePrediction'
import CityPrediction from './pages/pipeline/CityPrediction'
import PipelineAnalytics from './pages/pipeline/PipelineAnalytics'
import DistrictTrends from './pages/pipeline/DistrictTrends'
import ModelPerformance from './pages/pipeline/ModelPerformance'
import DatasetInformation from './pages/pipeline/DatasetInformation'
import SurveillanceDashboard from './pages/pipeline/SurveillanceDashboard'

function PrivateRoute({ children, role }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="h-screen flex items-center justify-center"><div className="animate-spin h-12 w-12 border-4 border-blue-500 rounded-full border-t-transparent"></div></div>
  if (!user) return <Navigate to="/login" />
  if (role && user.role !== role) return <Navigate to="/" />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/" element={<PrivateRoute><UserDashboard /></PrivateRoute>} />
      <Route path="/admin" element={<PrivateRoute role="admin"><AdminDashboard /></PrivateRoute>} />
      <Route path="/data-sources" element={<PrivateRoute><DataSources /></PrivateRoute>} />
      <Route path="/health-food" element={<PrivateRoute><HealthFood /></PrivateRoute>} />
      <Route path="/my-orders" element={<PrivateRoute><MyOrders /></PrivateRoute>} />
      <Route path="/architecture" element={<PrivateRoute><Architecture /></PrivateRoute>} />
      <Route path="/documentation" element={<PrivateRoute><Documentation /></PrivateRoute>} />
      <Route path="/pipeline" element={<PrivateRoute><PipelineDashboard /></PrivateRoute>} />
      <Route path="/pipeline/predict" element={<PrivateRoute><PipelinePrediction /></PrivateRoute>} />
      <Route path="/pipeline/city-prediction" element={<PrivateRoute><CityPrediction /></PrivateRoute>} />
      <Route path="/pipeline/analytics" element={<PrivateRoute><PipelineAnalytics /></PrivateRoute>} />
      <Route path="/pipeline/districts" element={<PrivateRoute><DistrictTrends /></PrivateRoute>} />
      <Route path="/pipeline/models" element={<PrivateRoute><ModelPerformance /></PrivateRoute>} />
      <Route path="/pipeline/datasets" element={<PrivateRoute><DatasetInformation /></PrivateRoute>} />
      <Route path="/surveillance" element={<PrivateRoute><SurveillanceDashboard /></PrivateRoute>} />
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  )
}
