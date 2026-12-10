import { ChangeEvent, useEffect, useMemo, useState } from "react"
import { Link } from "react-router-dom"
import {
  Briefcase,
  Search,
  MapPin,
  Building2,
  FileText,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  Upload,
  Clock,
  Send,
  X,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { SketchyDashboardLayout } from "@/components/layout/SketchyDashboardLayout"
import { SketchyCard } from "@/components/layout/SketchyCard"
import { api, API_BASE } from "@/lib/api"

interface JobOpening {
  id: number
  title: string
  raw_text: string
  requirements: string[]
  location?: string | null
  department?: string | null
  created_at?: string | null
  resume_count?: number
}

interface ApplicationItem {
  id: number
  job_id: number
  job_title: string
  department?: string | null
  location?: string | null
  file_name: string
  ats_score: number
  status: string
  applied_at?: string | null
  resume_url?: string | null
  matching_skills?: any[]
  missing_skills?: any[]
}

interface CompatibilityPreview {
  job_id: number
  file_name: string
  ats_score: number
  breakdown: Record<string, number>
  matching_skills: any[]
  partial_matches: any[]
  missing_skills: any[]
  suggestions: string[]
  summary?: string
}

const getSkillLabel = (s: any) => (typeof s === "object" ? s.requirement || s.skill || JSON.stringify(s) : String(s))

export default function BrowseJobs() {
  const [jobs, setJobs] = useState<JobOpening[]>([])
  const [applications, setApplications] = useState<ApplicationItem[]>([])
  const [savedResumeId, setSavedResumeId] = useState<number | null>(null)
  const [savedResumeName, setSavedResumeName] = useState<string | null>(null)

  const [selectedJob, setSelectedJob] = useState<JobOpening | null>(null)
  const [searchQuery, setSearchQuery] = useState("")
  const [departmentFilter, setDepartmentFilter] = useState("ALL")
  const [viewMode, setViewMode] = useState<"browse" | "applications">("browse")

  const [uploadFile, setUploadFile] = useState<File | null>(null)
  const [useSavedResume, setUseSavedResume] = useState(true)
  const [matchPreview, setMatchPreview] = useState<CompatibilityPreview | null>(null)

  const [loading, setLoading] = useState(true)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [applying, setApplying] = useState(false)
  const [banner, setBanner] = useState<{ type: "success" | "error"; text: string } | null>(null)

  const loadData = async () => {
    setLoading(true)
    try {
      const [jobsRes, appsRes, dashRes] = await Promise.all([
        api.get("/jobs/all"),
        api.get("/individual/applications"),
        api.get("/user/dashboard"),
      ])
      const jobList: JobOpening[] = jobsRes.data || []
      setJobs(jobList)
      setApplications(appsRes.data || [])
      if (dashRes.data?.dashboard_state?.resumeId) {
        setSavedResumeId(dashRes.data.dashboard_state.resumeId)
        setSavedResumeName(dashRes.data.dashboard_state.resumeName)
      } else {
        setUseSavedResume(false)
      }
      if (jobList.length > 0 && !selectedJob) {
        setSelectedJob(jobList[0])
      }
    } catch (err: any) {
      setBanner({ type: "error", text: err.response?.data?.detail || "Failed to load open jobs." })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const appliedByJobId = useMemo(() => {
    const map = new Map<number, ApplicationItem>()
    for (const app of applications) {
      map.set(app.job_id, app)
    }
    return map
  }, [applications])

  const departments = useMemo(() => {
    const set = new Set<string>()
    jobs.forEach((j) => {
      if (j.department) set.add(j.department)
    })
    return ["ALL", ...Array.from(set)]
  }, [jobs])

  const filteredJobs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return jobs.filter((job) => {
      if (departmentFilter !== "ALL" && job.department !== departmentFilter) return false
      if (!q) return true
      return (
        job.title.toLowerCase().includes(q) ||
        (job.department || "").toLowerCase().includes(q) ||
        (job.location || "").toLowerCase().includes(q) ||
        job.raw_text.toLowerCase().includes(q)
      )
    })
  }, [jobs, searchQuery, departmentFilter])

  const handleSelectJob = (job: JobOpening) => {
    setSelectedJob(job)
    setMatchPreview(null)
    setBanner(null)
  }

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null
    setUploadFile(file)
    if (file) setUseSavedResume(false)
    setMatchPreview(null)
  }

  const handlePreviewMatch = async () => {
    if (!selectedJob) return
    if (!uploadFile && !savedResumeId) {
      setBanner({ type: "error", text: "Upload a resume (.pdf, .docx, .txt) or scan one on your dashboard first." })
      return
    }
    setPreviewLoading(true)
    setBanner(null)
    try {
      const formData = new FormData()
      if (uploadFile && !useSavedResume) {
        formData.append("file", uploadFile)
      }
      const res = await api.post(`/jobs/${selectedJob.id}/preview-match`, formData)
      setMatchPreview(res.data)
    } catch (err: any) {
      setBanner({ type: "error", text: err.response?.data?.detail || "Compatibility check failed." })
    } finally {
      setPreviewLoading(false)
    }
  }

  const handleApply = async () => {
    if (!selectedJob) return
    if (appliedByJobId.has(selectedJob.id)) return

    if (!uploadFile && (!useSavedResume || !savedResumeId)) {
      setBanner({ type: "error", text: "Please upload a resume file or select your saved resume before applying." })
      return
    }

    setApplying(true)
    setBanner(null)
    try {
      let res
      if (uploadFile && !useSavedResume) {
        const formData = new FormData()
        formData.append("job_id", String(selectedJob.id))
        formData.append("file", uploadFile)
        res = await api.post("/individual/apply", formData)
      } else {
        const formData = new FormData()
        formData.append("job_id", String(selectedJob.id))
        if (savedResumeId) formData.append("resume_id", String(savedResumeId))
        res = await api.post("/individual/apply-existing", formData)
      }

      await loadData()
      setUploadFile(null)
      setBanner({
        type: "success",
        text: `Application submitted to "${selectedJob.title}" with ${Number(res.data?.ats_score ?? 0).toFixed(0)}% ATS match.`,
      })
    } catch (err: any) {
      setBanner({ type: "error", text: err.response?.data?.detail || "Application submission failed." })
    } finally {
      setApplying(false)
    }
  }

  const openResumeFile = async (url?: string | null) => {
    if (!url) return
    const fullUrl = url.startsWith("http") ? url : `${API_BASE.replace(/\/api$/, "")}${url}`
    try {
      const resp = await api.get(fullUrl, { responseType: "blob" })
      const contentType = resp.headers["content-type"] || "application/pdf"
      const blobUrl = URL.createObjectURL(new Blob([resp.data], { type: contentType }))
      window.open(blobUrl, "_blank")
    } catch {
      setBanner({ type: "error", text: "Could not download the stored resume file." })
    }
  }

  return (
    <SketchyDashboardLayout
      title="Browse Jobs & Apply"
      role="INDIVIDUAL"
      headerAction={
        <div className="inline-flex rounded-xl bg-slate-100 p-1 gap-1 border border-slate-200">
          <button
            onClick={() => setViewMode("browse")}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
              viewMode === "browse" ? "bg-slate-900 text-white" : "text-slate-600"
            }`}
          >
            Open Roles ({jobs.length})
          </button>
          <button
            onClick={() => setViewMode("applications")}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
              viewMode === "applications" ? "bg-slate-900 text-white" : "text-slate-600"
            }`}
          >
            My Applications ({applications.length})
          </button>
        </div>
      }
    >
      <div className="max-w-7xl mx-auto space-y-8">
        {banner && (
          <div
            className={`rounded-2xl border-2 px-5 py-4 flex items-center justify-between gap-4 ${
              banner.type === "success"
                ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                : "border-rose-300 bg-rose-50 text-rose-900"
            }`}
          >
            <div className="flex items-center gap-3 text-sm font-semibold">
              {banner.type === "success" ? <CheckCircle2 className="w-5 h-5 shrink-0" /> : <AlertCircle className="w-5 h-5 shrink-0" />}
              <span>{banner.text}</span>
            </div>
            <button onClick={() => setBanner(null)}>
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {viewMode === "browse" ? (
          <>
            {/* Search & Filters */}
            <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div className="relative flex-1 max-w-xl">
                <Search className="w-4 h-4 text-slate-400 absolute left-4 top-1/2 -translate-y-1/2" />
                <Input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search roles by title, skill, department, or location..."
                  className="pl-11 h-12 rounded-2xl bg-white"
                />
              </div>
              <div className="flex flex-wrap gap-2">
                {departments.map((dept) => (
                  <button
                    key={dept}
                    onClick={() => setDepartmentFilter(dept)}
                    className={`px-4 py-2 rounded-xl text-xs font-bold border transition-all ${
                      departmentFilter === dept
                        ? "bg-slate-900 text-white border-slate-900"
                        : "bg-white text-slate-700 border-slate-200 hover:border-slate-400"
                    }`}
                  >
                    {dept === "ALL" ? "All Departments" : dept}
                  </button>
                ))}
              </div>
            </div>

            {loading ? (
              <div className="rounded-3xl bg-white border border-slate-200 p-12 text-center text-slate-500">
                Loading open positions...
              </div>
            ) : filteredJobs.length === 0 ? (
              <div className="rounded-3xl bg-white border border-dashed border-slate-300 p-12 text-center space-y-2">
                <Briefcase className="w-10 h-10 text-slate-400 mx-auto" />
                <h3 className="text-xl font-black text-slate-900">No Matching Jobs Found</h3>
                <p className="text-sm text-slate-500">Try clearing your filters or check back once recruiters publish new openings.</p>
              </div>
            ) : (
              <div className="grid gap-6 lg:grid-cols-[0.95fr_1.35fr]">
                {/* Left: Jobs List */}
                <div className="space-y-4">
                  {filteredJobs.map((job) => {
                    const existingApp = appliedByJobId.get(job.id)
                    const isSelected = selectedJob?.id === job.id
                    return (
                      <button
                        key={job.id}
                        onClick={() => handleSelectJob(job)}
                        className={`w-full text-left rounded-3xl border-2 p-6 transition-all ${
                          isSelected
                            ? "border-slate-900 bg-white shadow-md"
                            : "border-slate-200 bg-white/80 hover:border-slate-400"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <h3 className="text-lg font-black text-slate-900">{job.title}</h3>
                            <div className="flex flex-wrap items-center gap-3 mt-1.5 text-xs text-slate-500">
                              <span className="inline-flex items-center gap-1">
                                <Building2 className="w-3.5 h-3.5" />
                                {job.department || "General"}
                              </span>
                              <span className="inline-flex items-center gap-1">
                                <MapPin className="w-3.5 h-3.5" />
                                {job.location || "Location unspecified"}
                              </span>
                            </div>
                          </div>
                          {existingApp ? (
                            <Badge className="bg-emerald-100 text-emerald-800 shrink-0">
                              Applied ({Number(existingApp.ats_score).toFixed(0)}%)
                            </Badge>
                          ) : (
                            <Badge variant="outline" className="shrink-0">Open</Badge>
                          )}
                        </div>
                        <p className="mt-3 text-xs text-slate-600 line-clamp-2">{job.raw_text}</p>
                        {job.requirements && job.requirements.length > 0 && (
                          <div className="mt-3 flex flex-wrap gap-1.5">
                            {job.requirements.slice(0, 4).map((req, idx) => (
                              <span key={idx} className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700">
                                {req}
                              </span>
                            ))}
                            {job.requirements.length > 4 && (
                              <span className="text-[11px] text-slate-400 font-semibold">
                                +{job.requirements.length - 4} more
                              </span>
                            )}
                          </div>
                        )}
                      </button>
                    )
                  })}
                </div>

                {/* Right: Job Details + Compatibility Check + Apply */}
                {selectedJob && (
                  <SketchyCard className="p-8 space-y-6 h-fit">
                    <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-5">
                      <div>
                        <p className="text-xs uppercase tracking-[0.3em] text-slate-400 font-bold">
                          {selectedJob.department || "Job Opening"}
                        </p>
                        <h2 className="text-3xl font-black text-slate-900 mt-1">{selectedJob.title}</h2>
                        <div className="flex flex-wrap items-center gap-4 mt-2 text-xs text-slate-500">
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="w-3.5 h-3.5" />
                            {selectedJob.location || "Location unspecified"}
                          </span>
                          {selectedJob.created_at && (
                            <span className="inline-flex items-center gap-1">
                              <Clock className="w-3.5 h-3.5" />
                              Posted {new Date(selectedJob.created_at).toLocaleDateString()}
                            </span>
                          )}
                        </div>
                      </div>
                      {appliedByJobId.has(selectedJob.id) && (
                        <Badge className="bg-emerald-100 text-emerald-800 px-3 py-1.5">
                          Status: {appliedByJobId.get(selectedJob.id)?.status || "Screened"}
                        </Badge>
                      )}
                    </div>

                    <div className="space-y-2">
                      <h3 className="text-xs font-bold uppercase tracking-widest text-slate-500">Job Description</h3>
                      <div className="rounded-2xl bg-slate-50 border border-slate-200 p-4 max-h-56 overflow-y-auto">
                        <p className="text-sm text-slate-700 whitespace-pre-wrap leading-relaxed">{selectedJob.raw_text}</p>
                      </div>
                    </div>

                    {selectedJob.requirements && selectedJob.requirements.length > 0 && (
                      <div className="space-y-2">
                        <h3 className="text-xs font-bold uppercase tracking-widest text-slate-500">Key Requirements</h3>
                        <div className="flex flex-wrap gap-2">
                          {selectedJob.requirements.map((req, idx) => (
                            <span key={idx} className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800">
                              {req}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Resume Selection + Preview Match + Apply */}
                    {!appliedByJobId.has(selectedJob.id) ? (
                      <div className="space-y-4 pt-4 border-t border-slate-100">
                        <h3 className="text-xs font-bold uppercase tracking-widest text-slate-500">
                          Resume for Match Check & Application
                        </h3>

                        {savedResumeId && (
                          <label className="flex items-center gap-3 p-3 rounded-2xl border border-slate-200 bg-slate-50 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={useSavedResume && !uploadFile}
                              onChange={(e) => {
                                setUseSavedResume(e.target.checked)
                                if (e.target.checked) setUploadFile(null)
                                setMatchPreview(null)
                              }}
                            />
                            <div className="text-sm">
                              <span className="font-bold text-slate-900">Use saved resume:</span>{" "}
                              <span className="text-slate-600">{savedResumeName || `Resume #${savedResumeId}`}</span>
                            </div>
                          </label>
                        )}

                        <label className="block rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-4 text-center cursor-pointer hover:border-slate-900 transition-all">
                          <input type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={handleFileChange} />
                          <div className="flex items-center justify-center gap-2 text-sm font-semibold text-slate-800">
                            <Upload className="w-4 h-4" />
                            {uploadFile ? `Selected: ${uploadFile.name}` : "Or upload a specific resume (.pdf, .docx, .txt)"}
                          </div>
                        </label>

                        <div className="flex flex-col sm:flex-row gap-3">
                          <Button
                            type="button"
                            variant="outline"
                            onClick={handlePreviewMatch}
                            disabled={previewLoading || (!uploadFile && !savedResumeId)}
                            className="flex-1 rounded-2xl border-2 border-slate-900 font-bold gap-2 py-5"
                          >
                            <Sparkles className="w-4 h-4" />
                            {previewLoading ? "Calculating Match..." : "Check Compatibility"}
                          </Button>
                          <Button
                            type="button"
                            onClick={handleApply}
                            disabled={applying || (!uploadFile && (!useSavedResume || !savedResumeId))}
                            className="flex-1 rounded-2xl bg-slate-900 hover:bg-black text-white font-bold gap-2 py-5"
                          >
                            <Send className="w-4 h-4" />
                            {applying ? "Submitting..." : "Apply Now"}
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5 space-y-2">
                        <p className="text-sm font-bold text-emerald-900">
                          You applied with {appliedByJobId.get(selectedJob.id)?.file_name}
                        </p>
                        <p className="text-xs text-emerald-800">
                          Recorded ATS Match:{" "}
                          <strong>{Number(appliedByJobId.get(selectedJob.id)?.ats_score ?? 0).toFixed(0)}%</strong> • Status:{" "}
                          <strong>{appliedByJobId.get(selectedJob.id)?.status || "Screened"}</strong>
                        </p>
                        <div className="flex gap-2 pt-1">
                          {appliedByJobId.get(selectedJob.id)?.resume_url && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => openResumeFile(appliedByJobId.get(selectedJob.id)?.resume_url)}
                              className="rounded-xl font-bold gap-1.5 bg-white"
                            >
                              <ExternalLink className="w-3.5 h-3.5" />
                              View Submitted Resume
                            </Button>
                          )}
                          <Button asChild size="sm" className="rounded-xl bg-slate-900 text-white font-bold">
                            <Link to="/individual/assessment">Practice Assessment</Link>
                          </Button>
                        </div>
                      </div>
                    )}

                    {/* Compatibility Match Preview Results */}
                    {matchPreview && matchPreview.job_id === selectedJob.id && (
                      <div className="rounded-2xl border-2 border-slate-900 bg-slate-50 p-5 space-y-4">
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="text-xs font-bold uppercase tracking-widest text-slate-500">
                              Compatibility Preview ({matchPreview.file_name})
                            </p>
                            <p className="text-3xl font-black text-slate-900 mt-1">
                              {Number(matchPreview.ats_score).toFixed(0)}% Match
                            </p>
                          </div>
                          <Badge className="bg-slate-900 text-white">Pre-Apply Check</Badge>
                        </div>

                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
                          {Object.entries(matchPreview.breakdown || {}).map(([k, v]) => (
                            <div key={k} className="rounded-xl bg-white p-2.5 border border-slate-200">
                              <p className="text-[10px] uppercase text-slate-400 font-bold">{k}</p>
                              <p className="text-sm font-black text-slate-900">{v}%</p>
                            </div>
                          ))}
                        </div>

                        <div className="grid sm:grid-cols-2 gap-3 text-xs">
                          <div>
                            <p className="font-bold text-emerald-700 mb-1.5">Matched ({matchPreview.matching_skills.length})</p>
                            <div className="flex flex-wrap gap-1.5">
                              {matchPreview.matching_skills.slice(0, 8).map((s, idx) => (
                                <span key={idx} className="rounded-full bg-emerald-100 text-emerald-800 px-2.5 py-0.5 font-semibold">
                                  {getSkillLabel(s)}
                                </span>
                              ))}
                            </div>
                          </div>
                          <div>
                            <p className="font-bold text-rose-700 mb-1.5">Missing ({matchPreview.missing_skills.length})</p>
                            <div className="flex flex-wrap gap-1.5">
                              {matchPreview.missing_skills.slice(0, 8).map((s, idx) => (
                                <span key={idx} className="rounded-full bg-rose-100 text-rose-800 px-2.5 py-0.5 font-semibold">
                                  {getSkillLabel(s)}
                                </span>
                              ))}
                            </div>
                          </div>
                        </div>

                        {matchPreview.suggestions && matchPreview.suggestions.length > 0 && (
                          <div className="space-y-1">
                            <p className="text-xs font-bold text-slate-600">Suggestions before applying:</p>
                            <ul className="list-disc pl-4 space-y-1 text-xs text-slate-600">
                              {matchPreview.suggestions.map((tip, i) => (
                                <li key={i}>{tip}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    )}
                  </SketchyCard>
                )}
              </div>
            )}
          </>
        ) : (
          /* Applications Tracking Tab */
          <div className="space-y-4">
            {applications.length === 0 ? (
              <div className="rounded-3xl bg-white border border-dashed border-slate-300 p-12 text-center space-y-3">
                <FileText className="w-10 h-10 text-slate-400 mx-auto" />
                <h3 className="text-xl font-black text-slate-900">No Applications Yet</h3>
                <p className="text-sm text-slate-500">Browse open recruiter roles and submit your resume to track statuses here.</p>
                <Button onClick={() => setViewMode("browse")} className="rounded-xl bg-slate-900 text-white font-bold">
                  Explore Jobs
                </Button>
              </div>
            ) : (
              applications.map((app) => (
                <div
                  key={app.id}
                  className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm flex flex-col gap-4 md:flex-row md:items-center md:justify-between"
                >
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2.5">
                      <h3 className="text-xl font-black text-slate-900">{app.job_title}</h3>
                      <Badge className="bg-purple-100 text-purple-800">{app.status || "Screened"}</Badge>
                    </div>
                    <p className="text-xs text-slate-500">
                      {[app.department, app.location].filter(Boolean).join(" • ") || "Role Application"} • Submitted file:{" "}
                      <span className="font-semibold text-slate-700">{app.file_name}</span>
                    </p>
                    <p className="text-xs text-slate-400">
                      Applied on {app.applied_at ? new Date(app.applied_at).toLocaleString() : "Unknown date"}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="rounded-2xl bg-slate-50 border border-slate-200 px-5 py-3 text-center">
                      <p className="text-[10px] uppercase tracking-wider text-slate-400 font-bold">ATS Match</p>
                      <p className="text-2xl font-black text-slate-900">{Number(app.ats_score).toFixed(0)}%</p>
                    </div>
                    {app.resume_url && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => openResumeFile(app.resume_url)}
                        className="rounded-xl font-bold gap-1.5"
                      >
                        <ExternalLink className="w-4 h-4" />
                        Resume
                      </Button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </SketchyDashboardLayout>
  )
}
