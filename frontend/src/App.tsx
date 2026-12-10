import { Routes, Route } from "react-router-dom"
import Login from "@/pages/auth/Login"
import Signup from "@/pages/auth/Signup"
import Dashboard from "@/pages/common/Dashboard"
import Resumes from "@/pages/recruiter/Resumes"
import JobOpenings from "@/pages/recruiter/JobOpenings"
import AIInsights from "@/pages/recruiter/AIInsights"
import Analytics from "@/pages/recruiter/Analytics"
import SettingsPage from "@/pages/common/Settings"
import AssessmentSuite from "@/pages/candidate/AssessmentSuite"
import Screening from "@/pages/recruiter/Screening"
import PreviewPage from "@/pages/common/Preview"
import Profile from "@/pages/candidate/Profile"
import BrowseJobs from "@/pages/candidate/BrowseJobs"
import { SketchyLanding } from "@/components/ui/Sketchy"
import ProtectedRoute from "@/components/layout/ProtectedRoute"

function App() {
  return (
    <Routes>
      <Route path="/" element={<SketchyLanding />} />
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
      <Route path="/resumes" element={<ProtectedRoute><Resumes /></ProtectedRoute>} />
      <Route path="/screening" element={<ProtectedRoute><Screening /></ProtectedRoute>} />
      <Route path="/jobs" element={<ProtectedRoute><JobOpenings /></ProtectedRoute>} />
      <Route path="/insights" element={<ProtectedRoute><AIInsights /></ProtectedRoute>} />
      <Route path="/analytics" element={<ProtectedRoute><Analytics /></ProtectedRoute>} />
      <Route path="/settings" element={<ProtectedRoute><SettingsPage /></ProtectedRoute>} />
      <Route path="/individual/assessment" element={<ProtectedRoute><AssessmentSuite /></ProtectedRoute>} />
      <Route path="/individual/jobs" element={<ProtectedRoute><BrowseJobs /></ProtectedRoute>} />
      <Route path="/individual/profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />
      <Route path="/preview" element={<ProtectedRoute><PreviewPage /></ProtectedRoute>} />
    </Routes>
  )
}

export default App

