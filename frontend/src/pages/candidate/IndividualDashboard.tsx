import { ChangeEvent, useState, useEffect } from "react"
import { Link } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { api, API_BASE } from "@/lib/api"
import { SketchyDashboardLayout } from "@/components/layout/SketchyDashboardLayout"
import { SketchyCard } from "@/components/layout/SketchyCard"
import {
  RefreshCw,
  FileText,
  ExternalLink,
  Maximize2,
  X,
  Briefcase,
  ClipboardCheck,
  ScanSearch,
  AlertCircle,
} from "lucide-react"

interface AssessmentRecord {
  id: number
  resume_id: number | null
  mcq_score: number
  dsa_score?: number
  interview_score?: number
  integrity_score: number
  overall_score: number
  interview_feedback?: { overall_impression?: string }
  completed_at: string | null
}

interface ResumeScanRecord {
  id: number
  file_name: string
  job_title: string
  ats_score: number
  matching_skills: string[]
  partial_matches: string[]
  missing_skills: string[]
  breakdown: Record<string, number | null>
  suggestions: string[]
  summary?: string
  uploaded_at: string | null
  resume_url?: string
}

interface ApplicationRecord {
  id: number
  job_id: number
  job_title: string
  department?: string | null
  location?: string | null
  file_name: string
  ats_score: number
  status: string
  applied_at: string | null
  matching_skills: string[]
  missing_skills: string[]
  resume_url?: string
}

interface ProfileSummary {
  user_id: number
  email: string
  role: string
  full_name?: string
  total_assessments: number
  total_scans?: number
  total_applications?: number
  average_score: number
}

interface AnalysisViewState {
  resumeId?: number
  finalScore: number
  ats_score: number
  breakdown: {
    skillMatch?: number | null
    experience?: number | null
    keywords?: number | null
    formatting?: number | null
  }
  matchingSkills: string[]
  partialMatches: string[]
  missingSkills: string[]
  suggestions: string[]
  summary?: string
}

export default function IndividualDashboard() {
  const [profile, setProfile] = useState<ProfileSummary | null>(null)
  const [assessments, setAssessments] = useState<AssessmentRecord[]>([])
  const [resumeScans, setResumeScans] = useState<ResumeScanRecord[]>([])
  const [applications, setApplications] = useState<ApplicationRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const [resumeFile, setResumeFile] = useState<File | null>(null)
  const [resumeId, setResumeId] = useState<number | null>(null)
  const [resumeName, setResumeName] = useState("")
  const [resumeText, setResumeText] = useState("")
  const [resumeUrl, setResumeUrl] = useState<string | null>(null)
  const [uploadedAt, setUploadedAt] = useState<string | null>(null)
  const [jobTitle, setJobTitle] = useState("Target Role")
  const [jobDescription, setJobDescription] = useState("")

  const [analysisResult, setAnalysisResult] = useState<AnalysisViewState | null>(null)
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [lastSynced, setLastSynced] = useState(new Date())
  const [activeTab, setActiveTab] = useState<"scans" | "assessments" | "applications">("scans")
  const [showPreviewModal, setShowPreviewModal] = useState(false)

  useEffect(() => {
    fetchData()
  }, [])

  const applyDashboardState = (state: any) => {
    if (!state) return
    if (state.resumeId) setResumeId(state.resumeId)
    if (state.resumeName) setResumeName(state.resumeName)
    if (typeof state.resumeText === "string") setResumeText(state.resumeText)
    if (state.resumeUrl) setResumeUrl(state.resumeUrl)
    if (state.uploadedAt) setUploadedAt(state.uploadedAt)
    if (state.jobTitle) setJobTitle(state.jobTitle)
    if (typeof state.jobDescription === "string") setJobDescription(state.jobDescription)
    if (state.analysisResult) {
      setAnalysisResult({
        resumeId: state.resumeId,
        finalScore: Number(state.analysisResult.finalScore ?? state.analysisResult.ats_score ?? 0),
        ats_score: Number(state.analysisResult.ats_score ?? 0),
        breakdown: state.analysisResult.breakdown || {},
        matchingSkills: state.analysisResult.matchingSkills || [],
        partialMatches: state.analysisResult.partialMatches || [],
        missingSkills: state.analysisResult.missingSkills || [],
        suggestions: state.analysisResult.suggestions || [],
        summary: state.analysisResult.summary || "",
      })
    }
  }

  const fetchData = async () => {
    const userStr = localStorage.getItem("user")
    if (!userStr) {
      setLoading(false)
      return
    }

    setLoading(true)
    setErrorMsg(null)
    try {
      const response = await api.get("/user/dashboard")
      const data = response.data
      setProfile(data.profile)
      setAssessments(data.assessments || data.history || [])
      setResumeScans(data.resume_scans || [])
      setApplications(data.applications || [])

      if (data.dashboard_state) {
        applyDashboardState(data.dashboard_state)
      }
      setLastSynced(new Date())
    } catch (err: any) {
      console.warn("Dashboard fetch failed:", err)
      setErrorMsg(err.response?.data?.detail || "Could not load dashboard data.")
    } finally {
      setLoading(false)
    }
  }

  const handleSync = async () => {
    await fetchData()
  }

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] || null
    setResumeFile(file)
    setResumeName(file ? file.name : "")

    if (!file) {
      return
    }

    if (file.type.startsWith("text") || file.name.toLowerCase().endsWith(".txt")) {
      const reader = new FileReader()
      reader.onload = (evt) => {
        setResumeText((evt.target?.result as string) || "")
      }
      reader.readAsText(file)
    } else {
      setResumeText(`Selected "${file.name}". Click "Analyze Resume" to extract and preview its full text.`)
    }
  }

  const handleAnalyze = async () => {
    if (!resumeFile) {
      setErrorMsg("Please select a resume file (.pdf, .docx, or .txt) before running analysis.")
      return
    }
    if (!jobDescription.trim()) {
      setErrorMsg("Please paste the job description to compare against your resume.")
      return
    }

    setIsAnalyzing(true)
    setErrorMsg(null)
    try {
      const formData = new FormData()
      formData.append("resume", resumeFile)
      formData.append("jd", jobDescription)
      formData.append("job_title", jobTitle.trim() || "Target Role")

      const response = await api.post("/assessment/analyze", formData)
      const analysisData = response.data.analysis || {}

      const toSkillList = (arr: any[]) =>
        (arr || []).map((s: any) => (typeof s === "object" ? s.skill || s.requirement || "" : String(s))).filter(Boolean)

      setResumeId(response.data.resume_id || null)
      setResumeUrl(response.data.resume_url || null)
      if (analysisData.resume_text) setResumeText(analysisData.resume_text)
      setUploadedAt(new Date().toISOString())

      setAnalysisResult({
        resumeId: response.data.resume_id,
        finalScore: Number(analysisData.ats_score ?? 0),
        ats_score: Number(analysisData.ats_score ?? 0),
        breakdown: analysisData.breakdown || {},
        matchingSkills: toSkillList(analysisData.matching_skills),
        partialMatches: toSkillList(analysisData.partial_matches),
        missingSkills: toSkillList(analysisData.missing_skills),
        suggestions: analysisData.suggestions || [],
        summary: analysisData.summary || "",
      })

      await fetchData()
    } catch (err: any) {
      console.error("Analyze error:", err)
      setErrorMsg(err.response?.data?.detail || err.message || "Resume analysis failed.")
    } finally {
      setIsAnalyzing(false)
    }
  }

  const handleOpenOriginalFile = async (url?: string | null) => {
    if (!url) return
    const fullUrl = url.startsWith("http") ? url : `${API_BASE.replace(/\/api$/, "")}${url}`
    try {
      const resp = await api.get(fullUrl, { responseType: "blob" })
      const contentType = resp.headers["content-type"] || "application/pdf"
      const blob = new Blob([resp.data], { type: contentType })
      const blobUrl = URL.createObjectURL(blob)
      window.open(blobUrl, "_blank")
    } catch {
      setErrorMsg("Unable to open the original resume file. It may no longer exist on disk.")
    }
  }

  const loadScanIntoView = (scan: ResumeScanRecord) => {
    setResumeId(scan.id)
    setResumeName(scan.file_name)
    setJobTitle(scan.job_title || "Resume ATS Scan")
    setResumeUrl(scan.resume_url || null)
    setUploadedAt(scan.uploaded_at)
    setAnalysisResult({
      resumeId: scan.id,
      finalScore: Number(scan.ats_score || 0),
      ats_score: Number(scan.ats_score || 0),
      breakdown: scan.breakdown || {},
      matchingSkills: scan.matching_skills || [],
      partialMatches: scan.partial_matches || [],
      missingSkills: scan.missing_skills || [],
      suggestions: scan.suggestions || [],
      summary: scan.summary || "",
    })
    window.scrollTo({ top: 0, behavior: "smooth" })
  }

  const getGreeting = () => {
    const hour = new Date().getHours()
    if (hour < 12) return "Good morning"
    if (hour < 18) return "Good afternoon"
    return "Good evening"
  }

  const formattedDate = new Date().toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  })

  const matchedSkills = analysisResult?.matchingSkills ?? []
  const partialSkills = analysisResult?.partialMatches ?? []
  const missingSkills = analysisResult?.missingSkills ?? []
  const topAts = Number(analysisResult?.ats_score ?? 0)
  const averageAssessmentScore = Number(profile?.average_score ?? 0)
  const assessmentsCount = assessments.length
  const scansCount = resumeScans.length
  const appsCount = applications.length

  const suggestionItems =
    analysisResult?.suggestions && analysisResult.suggestions.length > 0
      ? analysisResult.suggestions
      : [
          "Upload your resume (.pdf, .docx, or .txt) and compare it with a job description.",
          "Review matched, partial, and missing skills tailored to your target role.",
          "Browse open jobs to preview your compatibility before applying.",
        ]

  return (
    <SketchyDashboardLayout
      title="Candidate Dashboard"
      role="INDIVIDUAL"
      headerAction={
        <div className="flex items-center gap-2">
          <Button asChild variant="outline" size="sm" className="gap-2 font-bold text-slate-900 rounded-xl border-2 border-slate-900">
            <Link to="/individual/jobs">
              <Briefcase className="w-4 h-4" />
              Browse Jobs
            </Link>
          </Button>
          <Button variant="outline" size="sm" onClick={handleSync} className="gap-2 font-bold text-slate-900 rounded-xl border-2 border-slate-900">
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            Sync Data
          </Button>
        </div>
      }
    >
      <div className="max-w-7xl mx-auto space-y-10">
        {errorMsg && (
          <div className="rounded-2xl border-2 border-rose-300 bg-rose-50 px-5 py-4 flex items-center justify-between gap-4 text-rose-800">
            <div className="flex items-center gap-3 text-sm font-semibold">
              <AlertCircle className="w-5 h-5 shrink-0" />
              <span>{errorMsg}</span>
            </div>
            <button onClick={() => setErrorMsg(null)} className="text-rose-600 hover:text-rose-900">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Header Hero */}
        <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="space-y-3">
            <p className="text-sm uppercase tracking-[0.35em] text-slate-500">{getGreeting()}</p>
            <h1 className="text-5xl font-black text-slate-900 tracking-tight">
              {profile?.full_name || profile?.email?.split("@")[0] || "Candidate"}
            </h1>
            <p className="max-w-2xl text-slate-600 text-lg">
              Monitor your latest ATS scan, inspect skill gaps, apply to openings, and review completed assessments.
            </p>
          </div>
          <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
            <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Today</p>
            <p className="mt-2 text-2xl font-black text-slate-900">{formattedDate}</p>
            <p className="mt-3 text-xs uppercase tracking-[0.35em] text-slate-400">Last synced</p>
            <p className="mt-1 text-slate-900 font-semibold">
              {lastSynced.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
            </p>
          </div>
        </div>

        {/* Summary Metrics (strictly separated metrics) */}
        <section className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
            <p className="text-xs uppercase tracking-[0.35em] text-slate-400 mb-3">Latest ATS Score</p>
            <p className="text-4xl font-black text-slate-900">{analysisResult ? `${topAts.toFixed(0)}%` : "—"}</p>
            <p className="mt-2 text-xs text-slate-500 truncate">
              {resumeName ? `${resumeName}` : "No resume scanned yet"}
            </p>
          </div>
          <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
            <p className="text-xs uppercase tracking-[0.35em] text-slate-400 mb-3">Resume Scans</p>
            <p className="text-4xl font-black text-slate-900">{scansCount}</p>
            <p className="mt-2 text-xs text-slate-500">Standalone ATS compatibility checks.</p>
          </div>
          <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
            <p className="text-xs uppercase tracking-[0.35em] text-slate-400 mb-3">Job Applications</p>
            <p className="text-4xl font-black text-slate-900">{appsCount}</p>
            <p className="mt-2 text-xs text-slate-500">Active roles submitted & screened.</p>
          </div>
          <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
            <p className="text-xs uppercase tracking-[0.35em] text-slate-400 mb-3">Assessments Avg</p>
            <p className="text-4xl font-black text-slate-900">
              {assessmentsCount > 0 ? `${averageAssessmentScore.toFixed(0)}%` : "—"}
            </p>
            <p className="mt-2 text-xs text-slate-500">{assessmentsCount} technical assessment(s) completed.</p>
          </div>
        </section>

        {/* Latest Scan Banner + AI Suggestions */}
        <section className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <p className="text-xs uppercase tracking-[0.35em] text-slate-400">
                {analysisResult ? `Latest Scan • ${jobTitle}` : "AI Resume Insights"}
              </p>
              <h2 className="mt-2 text-2xl font-black text-slate-900">Smart Recommendations</h2>
              {uploadedAt && (
                <p className="text-xs text-slate-500 mt-1">
                  Restored from scan on {new Date(uploadedAt).toLocaleString()}
                </p>
              )}
            </div>
            <div className="flex flex-wrap gap-3">
              {resumeUrl && (
                <Button variant="outline" onClick={() => handleOpenOriginalFile(resumeUrl)} className="rounded-2xl gap-2 font-bold">
                  <ExternalLink className="w-4 h-4" />
                  Open Original
                </Button>
              )}
              <Button
                onClick={handleAnalyze}
                disabled={isAnalyzing}
                className="rounded-2xl bg-slate-900 hover:bg-black text-white px-6 py-4 font-bold"
              >
                {isAnalyzing ? "Running Analysis..." : "Run New Analysis"}
              </Button>
            </div>
          </div>

          <div className="mt-6 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {suggestionItems.map((item: any, idx: number) => (
              <div key={idx} className="rounded-2xl border border-slate-200 bg-slate-50 p-5">
                <p className="text-sm text-slate-700 leading-relaxed">
                  {typeof item === "object" ? item.reason || item.suggestion || JSON.stringify(item) : item}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Upload + Resume Preview */}
        <section className="grid gap-6 xl:grid-cols-[1.25fr_0.95fr]">
          <SketchyCard className="p-8 space-y-6">
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Main Analysis Section</p>
                <h2 className="text-2xl font-black text-slate-900">Upload Resume & Target JD</h2>
              </div>
              <Badge className="bg-slate-100 text-slate-900 font-bold text-xs px-3 py-1.5 rounded-full">
                {resumeFile?.name || resumeName || "No file selected"}
              </Badge>
            </div>

            <div className="space-y-5">
              <div className="space-y-2">
                <p className="text-sm font-semibold text-slate-900">Upload Resume</p>
                <label className="block rounded-3xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center cursor-pointer hover:border-slate-900 transition-colors">
                  <input type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={handleFileChange} />
                  <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-900">
                    <FileText className="w-6 h-6" />
                  </div>
                  <p className="text-sm font-semibold text-slate-900">
                    {resumeFile ? resumeFile.name : resumeName ? `Saved: ${resumeName} (click to replace)` : "Click to upload your resume"}
                  </p>
                  <p className="text-xs text-slate-500 mt-1">Supports PDF, DOCX, or TXT</p>
                </label>
              </div>

              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-900">Target Job Title</label>
                <input
                  type="text"
                  value={jobTitle}
                  onChange={(e) => setJobTitle(e.target.value)}
                  placeholder="e.g. Full Stack Engineer"
                  className="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800 focus:border-slate-900 focus:outline-none"
                />
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-semibold text-slate-900">Job Description</p>
                  <span className="text-xs uppercase tracking-[0.3em] text-slate-400">Required</span>
                </div>
                <textarea
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                  rows={6}
                  placeholder="Paste the job description requirements here..."
                  className="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 focus:border-slate-900 focus:outline-none resize-none"
                />
              </div>

              <Button
                onClick={handleAnalyze}
                disabled={isAnalyzing || !resumeFile}
                className="w-full rounded-2xl bg-slate-900 hover:bg-black text-white py-5 font-bold"
              >
                {isAnalyzing ? "Analyzing Resume..." : "Analyze Resume"}
              </Button>
            </div>
          </SketchyCard>

          <SketchyCard className="p-8 flex flex-col">
            <div className="flex items-center justify-between mb-4">
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Extracted Content</p>
                <h2 className="text-2xl font-black text-slate-900">Resume Preview</h2>
              </div>
              <div className="flex items-center gap-2">
                {resumeText && (
                  <Button variant="outline" size="sm" onClick={() => setShowPreviewModal(true)} className="rounded-xl gap-1.5">
                    <Maximize2 className="w-3.5 h-3.5" />
                    Expand
                  </Button>
                )}
              </div>
            </div>
            <div className="flex-1 min-h-[360px] max-h-[460px] rounded-2xl bg-slate-50 p-5 overflow-y-auto border border-slate-200">
              <pre className="whitespace-pre-wrap text-xs sm:text-sm leading-6 text-slate-700 font-sans">
                {resumeText || "Your extracted PDF, DOCX, or TXT resume text will appear here."}
              </pre>
            </div>
          </SketchyCard>
        </section>

        {/* ATS Breakdown */}
        <section className="space-y-4">
          <div>
            <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Score Breakdown</p>
            <h2 className="text-2xl font-black text-slate-900">How Your Resume Scored</h2>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[
              { label: "Skill Match", value: analysisResult?.breakdown?.skillMatch },
              { label: "Experience Fit", value: analysisResult?.breakdown?.experience },
              { label: "Keyword Coverage", value: analysisResult?.breakdown?.keywords },
              { label: "Formatting", value: analysisResult?.breakdown?.formatting },
            ].map((item) => (
              <div key={item.label} className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
                <p className="text-xs uppercase tracking-[0.35em] text-slate-400 font-bold mb-3">{item.label}</p>
                <p className="text-4xl font-black text-slate-900">
                  {typeof item.value === "number" ? `${item.value}%` : "—"}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Matched / Partial / Missing Skills */}
        <section className="grid gap-6 lg:grid-cols-3">
          <SketchyCard className="p-7">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-black text-slate-900">Matched Skills</h2>
              <Badge className="bg-emerald-100 text-emerald-700 px-3 py-1 rounded-full">{matchedSkills.length}</Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              {matchedSkills.length > 0 ? (
                matchedSkills.map((skill, idx) => (
                  <span key={idx} className="rounded-full bg-emerald-100 px-3.5 py-1.5 text-xs font-semibold text-emerald-800">
                    {skill}
                  </span>
                ))
              ) : (
                <p className="text-sm text-slate-400">No matched skills recorded yet.</p>
              )}
            </div>
          </SketchyCard>

          <SketchyCard className="p-7">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-black text-slate-900">Partial Matches</h2>
              <Badge className="bg-amber-100 text-amber-800 px-3 py-1 rounded-full">{partialSkills.length}</Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              {partialSkills.length > 0 ? (
                partialSkills.map((skill, idx) => (
                  <span key={idx} className="rounded-full bg-amber-100 px-3.5 py-1.5 text-xs font-semibold text-amber-800">
                    {skill}
                  </span>
                ))
              ) : (
                <p className="text-sm text-slate-400">No partial matches identified.</p>
              )}
            </div>
          </SketchyCard>

          <SketchyCard className="p-7">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-black text-slate-900">Missing Skills</h2>
              <Badge className="bg-rose-100 text-rose-700 px-3 py-1 rounded-full">{missingSkills.length}</Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              {missingSkills.length > 0 ? (
                missingSkills.map((skill, idx) => (
                  <span key={idx} className="rounded-full bg-rose-100 px-3.5 py-1.5 text-xs font-semibold text-rose-800">
                    {skill}
                  </span>
                ))
              ) : (
                <p className="text-sm text-slate-400">No missing skills detected.</p>
              )}
            </div>
          </SketchyCard>
        </section>

        {/* Separated History Sections: Resume Scans vs Completed Assessments vs Job Applications */}
        <section className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm space-y-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-xs uppercase tracking-[0.35em] text-slate-400 font-bold">Activity Records</p>
              <h2 className="text-2xl font-black text-slate-900">Scans, Assessments & Applications</h2>
            </div>
            <div className="inline-flex rounded-2xl bg-slate-100 p-1 gap-1">
              <button
                onClick={() => setActiveTab("scans")}
                className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 transition-all ${
                  activeTab === "scans" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                <ScanSearch className="w-3.5 h-3.5" />
                Resume Scans ({resumeScans.length})
              </button>
              <button
                onClick={() => setActiveTab("assessments")}
                className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 transition-all ${
                  activeTab === "assessments" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                <ClipboardCheck className="w-3.5 h-3.5" />
                Completed Assessments ({assessments.length})
              </button>
              <button
                onClick={() => setActiveTab("applications")}
                className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 transition-all ${
                  activeTab === "applications" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                <Briefcase className="w-3.5 h-3.5" />
                Job Applications ({applications.length})
              </button>
            </div>
          </div>

          {activeTab === "scans" && (
            <div className="space-y-4">
              {resumeScans.length > 0 ? (
                resumeScans.map((scan) => (
                  <div
                    key={scan.id}
                    className="rounded-2xl border border-slate-200 bg-slate-50 p-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-black text-slate-900">{scan.job_title}</p>
                        <Badge className="bg-blue-100 text-blue-800 text-[10px]">ATS Scan</Badge>
                      </div>
                      <p className="text-xs text-slate-500 mt-1">
                        {scan.file_name} • {scan.uploaded_at ? new Date(scan.uploaded_at).toLocaleString() : "Date unavailable"}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="rounded-2xl bg-white px-4 py-2 border border-slate-200 text-center">
                        <p className="text-[10px] uppercase tracking-wider text-slate-400 font-bold">ATS Score</p>
                        <p className="text-lg font-black text-slate-900">{Number(scan.ats_score).toFixed(0)}%</p>
                      </div>
                      <Button variant="outline" size="sm" onClick={() => loadScanIntoView(scan)} className="rounded-xl font-bold">
                        Inspect
                      </Button>
                    </div>
                  </div>
                ))
              ) : (
                <div className="text-center p-8 bg-slate-50 rounded-2xl border border-dashed border-slate-300 text-slate-500 text-sm">
                  No standalone resume scans yet. Upload a resume above to run an ATS compatibility scan.
                </div>
              )}
            </div>
          )}

          {activeTab === "assessments" && (
            <div className="space-y-4">
              {assessments.length > 0 ? (
                assessments.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-2xl border border-slate-200 bg-slate-50 p-5 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-black text-slate-900">Assessment #{item.id}</p>
                        <Badge className="bg-emerald-100 text-emerald-800 text-[10px]">Completed</Badge>
                      </div>
                      <p className="text-xs text-slate-500 mt-1">
                        {item.completed_at ? new Date(item.completed_at).toLocaleString() : "Date unavailable"}
                      </p>
                      {item.interview_feedback?.overall_impression && (
                        <p className="text-xs text-slate-600 mt-2 max-w-xl line-clamp-2">
                          {item.interview_feedback.overall_impression}
                        </p>
                      )}
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-center">
                      <div className="rounded-xl bg-white p-2.5 border border-slate-200">
                        <p className="text-[10px] uppercase text-slate-400 font-bold">Technical</p>
                        <p className="text-base font-black text-slate-900">{item.overall_score}%</p>
                      </div>
                      <div className="rounded-xl bg-white p-2.5 border border-slate-200">
                        <p className="text-[10px] uppercase text-slate-400 font-bold">MCQ</p>
                        <p className="text-base font-black text-slate-900">{item.mcq_score}%</p>
                      </div>
                      <div className="rounded-xl bg-white p-2.5 border border-slate-200">
                        <p className="text-[10px] uppercase text-slate-400 font-bold">DSA</p>
                        <p className="text-base font-black text-slate-900">{item.dsa_score ?? 0}%</p>
                      </div>
                      <div className="rounded-xl bg-white p-2.5 border border-slate-200">
                        <p className="text-[10px] uppercase text-slate-400 font-bold">Interview</p>
                        <p className="text-base font-black text-slate-900">{item.interview_score ?? 0}%</p>
                      </div>
                      <div className="rounded-xl bg-white p-2.5 border border-slate-200">
                        <p className="text-[10px] uppercase text-slate-400 font-bold">Integrity</p>
                        <p className="text-base font-black text-slate-900">{item.integrity_score}%</p>
                      </div>
                    </div>
                  </div>
                ))
              ) : (
                <div className="text-center p-8 bg-slate-50 rounded-2xl border border-dashed border-slate-300 space-y-3">
                  <p className="text-slate-500 text-sm">No proctored assessments completed yet.</p>
                  <Button asChild size="sm" className="rounded-xl bg-slate-900 text-white font-bold">
                    <Link to="/individual/assessment">Take Assessment</Link>
                  </Button>
                </div>
              )}
            </div>
          )}

          {activeTab === "applications" && (
            <div className="space-y-4">
              {applications.length > 0 ? (
                applications.map((app) => (
                  <div
                    key={app.id}
                    className="rounded-2xl border border-slate-200 bg-slate-50 p-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-black text-slate-900">{app.job_title}</p>
                        <Badge className="bg-purple-100 text-purple-800 text-[10px]">{app.status || "Screened"}</Badge>
                      </div>
                      <p className="text-xs text-slate-500 mt-1">
                        {[app.department, app.location].filter(Boolean).join(" • ") || "Role Application"} • {app.file_name}
                      </p>
                      <p className="text-xs text-slate-400 mt-0.5">
                        Applied {app.applied_at ? new Date(app.applied_at).toLocaleString() : "recently"}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="rounded-2xl bg-white px-4 py-2 border border-slate-200 text-center">
                        <p className="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Match</p>
                        <p className="text-lg font-black text-slate-900">{Number(app.ats_score).toFixed(0)}%</p>
                      </div>
                      {app.resume_url && (
                        <Button variant="outline" size="sm" onClick={() => handleOpenOriginalFile(app.resume_url)} className="rounded-xl font-bold">
                          Resume
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              ) : (
                <div className="text-center p-8 bg-slate-50 rounded-2xl border border-dashed border-slate-300 space-y-3">
                  <p className="text-slate-500 text-sm">You have not applied to any recruiter job openings yet.</p>
                  <Button asChild size="sm" className="rounded-xl bg-slate-900 text-white font-bold">
                    <Link to="/individual/jobs">Browse Open Jobs</Link>
                  </Button>
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {/* Full Resume Preview Modal */}
      {showPreviewModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-3xl w-full max-h-[85vh] flex flex-col border-2 border-slate-900 shadow-2xl">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="font-black text-lg text-slate-900">{resumeName || "Resume Preview"}</h3>
                <p className="text-xs text-slate-500">Extracted plain-text content</p>
              </div>
              <Button variant="ghost" size="icon" onClick={() => setShowPreviewModal(false)}>
                <X className="w-5 h-5" />
              </Button>
            </div>
            <div className="p-6 overflow-y-auto flex-1 bg-slate-50 rounded-b-3xl">
              <pre className="whitespace-pre-wrap text-sm leading-6 text-slate-800 font-sans">{resumeText}</pre>
            </div>
          </div>
        </div>
      )}
    </SketchyDashboardLayout>
  )
}
