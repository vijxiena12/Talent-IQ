import { ChangeEvent, useEffect, useState } from "react"
import {
  Mail,
  Phone,
  MapPin,
  ExternalLink,
  RefreshCw,
  FileText,
  Pencil,
  Save,
  X,
  Plus,
  Trash2,
  CheckCircle2,
  AlertCircle,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { SketchyDashboardLayout } from "@/components/layout/SketchyDashboardLayout"
import { SketchyCard } from "@/components/layout/SketchyCard"
import { api, API_BASE } from "@/lib/api"

interface ExperienceItem {
  role: string
  company?: string | null
  period?: string | null
  description?: string | null
}

interface ProjectItem {
  title: string
  period?: string | null
  description?: string | null
}

interface ResumeProfile {
  name: string | null
  title: string | null
  location: string | null
  email: string
  phone: string | null
  summary: string | null
  skills: string[]
  experience: ExperienceItem[]
  projects: ProjectItem[]
  experience_years?: number
  ats_score?: number | null
  resume_id?: number | null
  resume_file_name?: string | null
  uploaded_at?: string | null
  resume_url?: string | null
}

export default function Profile() {
  const [profile, setProfile] = useState<ResumeProfile | null>(null)
  const [hasProfile, setHasProfile] = useState(false)
  const [hasResume, setHasResume] = useState(false)
  const [resumeFile, setResumeFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState(false)
  const [banner, setBanner] = useState<{ type: "success" | "error"; text: string } | null>(null)

  // Editable form state
  const [draftName, setDraftName] = useState("")
  const [draftTitle, setDraftTitle] = useState("")
  const [draftLocation, setDraftLocation] = useState("")
  const [draftPhone, setDraftPhone] = useState("")
  const [draftSummary, setDraftSummary] = useState("")
  const [draftSkills, setDraftSkills] = useState<string[]>([])
  const [newSkill, setNewSkill] = useState("")
  const [draftExperience, setDraftExperience] = useState<ExperienceItem[]>([])
  const [draftProjects, setDraftProjects] = useState<ProjectItem[]>([])

  const hydrateDraft = (p: ResumeProfile) => {
    setDraftName(p.name || "")
    setDraftTitle(p.title || "")
    setDraftLocation(p.location || "")
    setDraftPhone(p.phone || "")
    setDraftSummary(p.summary || "")
    setDraftSkills(p.skills || [])
    setDraftExperience(p.experience || [])
    setDraftProjects(p.projects || [])
  }

  const fetchProfile = async () => {
    try {
      const response = await api.get("/individual/profile")
      const data = response.data
      if (data?.profile) {
        setProfile(data.profile)
        setHasProfile(Boolean(data.has_profile))
        setHasResume(Boolean(data.has_resume))
        hydrateDraft(data.profile)
      }
    } catch (err: any) {
      console.error("Failed to fetch profile:", err)
      setBanner({ type: "error", text: err.response?.data?.detail || "Failed to load profile." })
    }
  }

  useEffect(() => {
    fetchProfile()
  }, [])

  const handleDownloadResume = async (e: React.MouseEvent<HTMLAnchorElement>) => {
    e.preventDefault()
    if (!profile?.resume_url) return
    const url = profile.resume_url.startsWith("http")
      ? profile.resume_url
      : `${API_BASE.replace(/\/api$/, "")}${profile.resume_url}`
    try {
      const response = await api.get(url, { responseType: "blob" })
      const contentType = response.headers["content-type"] || "application/pdf"
      const blob = new Blob([response.data], { type: contentType })
      const fileURL = URL.createObjectURL(blob)
      window.open(fileURL, "_blank")
    } catch (err) {
      console.error("Error opening resume:", err)
      setBanner({ type: "error", text: "Failed to view the resume file." })
    }
  }

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] || null
    setResumeFile(file)
  }

  const handleAnalyze = async () => {
    if (!resumeFile) {
      setBanner({ type: "error", text: "Please select a .pdf, .docx, or .txt resume file first." })
      return
    }
    setLoading(true)
    setBanner(null)
    try {
      const formData = new FormData()
      formData.append("resume", resumeFile)
      formData.append("jd", "General profile skill and experience extraction")
      formData.append("job_title", draftTitle.trim() || "Profile Analysis")

      await api.post("/assessment/analyze", formData)
      await fetchProfile()
      setResumeFile(null)
      setBanner({ type: "success", text: "Resume parsed and profile updated from genuine resume content." })
    } catch (err: any) {
      setBanner({ type: "error", text: err.response?.data?.detail || err.message || "Failed to parse resume." })
    } finally {
      setLoading(false)
    }
  }

  const handleSyncResume = async () => {
    setSyncing(true)
    setBanner(null)
    try {
      const response = await api.post("/individual/sync-resume")
      if (response.data?.profile) {
        setProfile(response.data.profile)
        setHasProfile(true)
        setHasResume(Boolean(response.data.has_resume))
        hydrateDraft(response.data.profile)
      }
      setBanner({ type: "success", text: "Profile synced cleanly from your latest uploaded resume." })
    } catch (err: any) {
      setBanner({
        type: "error",
        text: err.response?.data?.detail || "Could not sync from resume. Upload a resume first.",
      })
    } finally {
      setSyncing(false)
    }
  }

  const handleSaveEdits = async () => {
    setSaving(true)
    setBanner(null)
    try {
      const response = await api.put("/individual/profile", {
        full_name: draftName.trim() || null,
        title: draftTitle.trim() || null,
        location: draftLocation.trim() || null,
        phone: draftPhone.trim() || null,
        summary: draftSummary.trim() || null,
        skills: draftSkills,
        experience: draftExperience,
        projects: draftProjects,
      })
      if (response.data?.profile) {
        setProfile(response.data.profile)
        setHasProfile(true)
        hydrateDraft(response.data.profile)
      }
      setEditing(false)
      setBanner({ type: "success", text: "Profile changes saved." })
    } catch (err: any) {
      setBanner({ type: "error", text: err.response?.data?.detail || "Failed to save profile edits." })
    } finally {
      setSaving(false)
    }
  }

  const addSkillTag = () => {
    const cleaned = newSkill.trim()
    if (!cleaned) return
    if (!draftSkills.some((s) => s.toLowerCase() === cleaned.toLowerCase())) {
      setDraftSkills([...draftSkills, cleaned])
    }
    setNewSkill("")
  }

  const displayName = profile?.name || profile?.email?.split("@")[0] || "Candidate"

  return (
    <SketchyDashboardLayout
      title="My Profile"
      role="INDIVIDUAL"
      headerAction={
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleSyncResume}
            disabled={syncing || !hasResume}
            className="rounded-xl font-bold gap-2 text-slate-900 border-2 border-slate-900"
          >
            <RefreshCw className={`w-4 h-4 ${syncing ? "animate-spin" : ""}`} />
            {syncing ? "Syncing..." : "Sync Resume"}
          </Button>
          {!editing ? (
            <Button
              size="sm"
              onClick={() => setEditing(true)}
              className="rounded-xl font-bold gap-2 bg-slate-900 text-white hover:bg-black"
            >
              <Pencil className="w-4 h-4" />
              Edit Profile
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                if (profile) hydrateDraft(profile)
                setEditing(false)
              }}
              className="rounded-xl font-bold gap-1.5"
            >
              <X className="w-4 h-4" />
              Cancel
            </Button>
          )}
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

        <div className="grid gap-6 xl:grid-cols-[1.25fr_0.75fr]">
          {/* Main Profile Card (either edit mode or genuine view mode) */}
          {editing ? (
            <div className="rounded-3xl border-2 border-slate-900 bg-white p-8 shadow-sm space-y-6">
              <div className="flex items-center justify-between">
                <h2 className="text-2xl font-black text-slate-900">Edit Profile</h2>
                <Button onClick={handleSaveEdits} disabled={saving} className="rounded-xl bg-slate-900 text-white gap-2 font-bold">
                  <Save className="w-4 h-4" />
                  {saving ? "Saving..." : "Save Changes"}
                </Button>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Full Name</label>
                  <Input value={draftName} onChange={(e) => setDraftName(e.target.value)} placeholder="Your full name" />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Headline / Role</label>
                  <Input value={draftTitle} onChange={(e) => setDraftTitle(e.target.value)} placeholder="e.g. Backend Engineer" />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Location</label>
                  <Input value={draftLocation} onChange={(e) => setDraftLocation(e.target.value)} placeholder="City, State / Country" />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Phone</label>
                  <Input value={draftPhone} onChange={(e) => setDraftPhone(e.target.value)} placeholder="Phone number" />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Professional Summary</label>
                <textarea
                  rows={4}
                  value={draftSummary}
                  onChange={(e) => setDraftSummary(e.target.value)}
                  placeholder="Write a genuine summary of your background..."
                  className="w-full rounded-2xl border border-slate-200 p-3 text-sm text-slate-800 focus:border-slate-900 focus:outline-none"
                />
              </div>

              <div className="space-y-3">
                <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Skills</label>
                <div className="flex gap-2">
                  <Input
                    value={newSkill}
                    onChange={(e) => setNewSkill(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault()
                        addSkillTag()
                      }
                    }}
                    placeholder="Add a skill (e.g. FastAPI)"
                  />
                  <Button type="button" variant="outline" onClick={addSkillTag} className="gap-1">
                    <Plus className="w-4 h-4" />
                    Add
                  </Button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {draftSkills.map((skill, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-800"
                    >
                      {skill}
                      <button
                        type="button"
                        onClick={() => setDraftSkills(draftSkills.filter((_, i) => i !== idx))}
                        className="text-slate-500 hover:text-rose-600"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </span>
                  ))}
                </div>
              </div>

              {/* Editable Experience */}
              <div className="space-y-3 pt-2 border-t border-slate-100">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Experience</label>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setDraftExperience([...draftExperience, { role: "", company: "", period: "", description: "" }])}
                    className="gap-1 rounded-xl"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Role
                  </Button>
                </div>
                {draftExperience.map((exp, idx) => (
                  <div key={idx} className="rounded-2xl border border-slate-200 p-4 space-y-3 bg-slate-50">
                    <div className="flex justify-between items-center gap-2">
                      <Input
                        placeholder="Role"
                        value={exp.role}
                        onChange={(e) => {
                          const next = [...draftExperience]
                          next[idx] = { ...next[idx], role: e.target.value }
                          setDraftExperience(next)
                        }}
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        onClick={() => setDraftExperience(draftExperience.filter((_, i) => i !== idx))}
                      >
                        <Trash2 className="w-4 h-4 text-rose-500" />
                      </Button>
                    </div>
                    <div className="grid sm:grid-cols-2 gap-2">
                      <Input
                        placeholder="Company"
                        value={exp.company || ""}
                        onChange={(e) => {
                          const next = [...draftExperience]
                          next[idx] = { ...next[idx], company: e.target.value }
                          setDraftExperience(next)
                        }}
                      />
                      <Input
                        placeholder="Dates (e.g. Jan 2022 - Present)"
                        value={exp.period || ""}
                        onChange={(e) => {
                          const next = [...draftExperience]
                          next[idx] = { ...next[idx], period: e.target.value }
                          setDraftExperience(next)
                        }}
                      />
                    </div>
                    <textarea
                      rows={2}
                      placeholder="Description"
                      value={exp.description || ""}
                      onChange={(e) => {
                        const next = [...draftExperience]
                        next[idx] = { ...next[idx], description: e.target.value }
                        setDraftExperience(next)
                      }}
                      className="w-full rounded-xl border border-slate-200 bg-white p-2.5 text-sm"
                    />
                  </div>
                ))}
              </div>

              {/* Editable Projects */}
              <div className="space-y-3 pt-2 border-t border-slate-100">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500">Projects</label>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setDraftProjects([...draftProjects, { title: "", period: "", description: "" }])}
                    className="gap-1 rounded-xl"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Project
                  </Button>
                </div>
                {draftProjects.map((proj, idx) => (
                  <div key={idx} className="rounded-2xl border border-slate-200 p-4 space-y-3 bg-slate-50">
                    <div className="flex justify-between items-center gap-2">
                      <Input
                        placeholder="Project title"
                        value={proj.title}
                        onChange={(e) => {
                          const next = [...draftProjects]
                          next[idx] = { ...next[idx], title: e.target.value }
                          setDraftProjects(next)
                        }}
                      />
                      <Input
                        placeholder="Dates (optional)"
                        value={proj.period || ""}
                        onChange={(e) => {
                          const next = [...draftProjects]
                          next[idx] = { ...next[idx], period: e.target.value }
                          setDraftProjects(next)
                        }}
                        className="max-w-[180px]"
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        onClick={() => setDraftProjects(draftProjects.filter((_, i) => i !== idx))}
                      >
                        <Trash2 className="w-4 h-4 text-rose-500" />
                      </Button>
                    </div>
                    <textarea
                      rows={2}
                      placeholder="Project description"
                      value={proj.description || ""}
                      onChange={(e) => {
                        const next = [...draftProjects]
                        next[idx] = { ...next[idx], description: e.target.value }
                        setDraftProjects(next)
                      }}
                      className="w-full rounded-xl border border-slate-200 bg-white p-2.5 text-sm"
                    />
                  </div>
                ))}
              </div>
            </div>
          ) : !hasProfile && !hasResume ? (
            <div className="rounded-3xl border border-slate-200 bg-white p-12 shadow-sm text-center flex flex-col items-center justify-center min-h-[420px]">
              <div className="mx-auto mb-6 flex h-20 w-20 items-center justify-center rounded-3xl bg-slate-100 text-slate-900">
                <FileText className="w-10 h-10 text-slate-400" />
              </div>
              <h2 className="text-3xl font-black text-slate-900">No Profile Generated Yet</h2>
              <p className="text-slate-500 max-w-md mt-4 leading-relaxed">
                Upload a PDF, DOCX, or TXT resume on the right to extract genuine skills, dates, and highlights—or click Edit Profile above to enter your details manually.
              </p>
            </div>
          ) : (
            <div className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div>
                  <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Candidate Profile</p>
                  <h1 className="text-4xl font-black text-slate-900 mt-2">{displayName}</h1>
                  <p className="text-slate-500 mt-1">
                    {profile?.title || "Role headline unavailable"} • {profile?.location || "Location unavailable"}
                  </p>
                </div>
                <div className="space-y-2 text-left sm:text-right">
                  {typeof profile?.ats_score === "number" ? (
                    <Badge className="bg-emerald-100 text-emerald-700">Latest ATS {profile.ats_score.toFixed(0)}%</Badge>
                  ) : (
                    <Badge variant="outline">No ATS Scan Yet</Badge>
                  )}
                  <p className="text-xs text-slate-500">
                    {profile?.uploaded_at ? `Updated ${new Date(profile.uploaded_at).toLocaleString()}` : "Manual profile"}
                  </p>
                </div>
              </div>

              <div className="mt-8 grid gap-6 sm:grid-cols-2">
                <div className="space-y-3">
                  <h2 className="text-xs uppercase tracking-[0.35em] text-slate-400 font-bold">Contact Details</h2>
                  <div className="space-y-2 text-slate-700 text-sm">
                    <div className="flex items-center gap-2">
                      <Mail className="w-4 h-4 text-slate-400" />
                      <span>{profile?.email || "Unavailable"}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <Phone className="w-4 h-4 text-slate-400" />
                      <span className={profile?.phone ? "" : "text-slate-400 italic"}>
                        {profile?.phone || "Phone unavailable"}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <MapPin className="w-4 h-4 text-slate-400" />
                      <span className={profile?.location ? "" : "text-slate-400 italic"}>
                        {profile?.location || "Location unavailable"}
                      </span>
                    </div>
                  </div>
                </div>
                <div className="space-y-3">
                  <h2 className="text-xs uppercase tracking-[0.35em] text-slate-400 font-bold">Stored Resume</h2>
                  {profile?.resume_url ? (
                    <div className="space-y-1">
                      <a
                        href="#"
                        onClick={handleDownloadResume}
                        className="inline-flex items-center gap-2 text-slate-900 font-semibold underline text-sm"
                      >
                        <ExternalLink className="w-4 h-4" />
                        {profile.resume_file_name || "View uploaded resume"}
                      </a>
                    </div>
                  ) : (
                    <p className="text-slate-400 italic text-sm">No resume file stored yet.</p>
                  )}
                </div>
              </div>

              <div className="mt-8 space-y-3">
                <h2 className="text-xl font-black text-slate-900">Summary</h2>
                <p className={profile?.summary ? "text-slate-600 leading-relaxed" : "text-slate-400 italic text-sm"}>
                  {profile?.summary || "Summary unavailable. Upload a resume or click Edit Profile to add a summary."}
                </p>
              </div>
            </div>
          )}

          {/* Right Sidebar: Upload & Extracted Skills */}
          <div className="space-y-6">
            <SketchyCard className="p-8">
              <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Resume Upload</p>
              <h2 className="text-2xl font-black text-slate-900 mt-1">Parse Resume</h2>

              <div className="mt-6 space-y-4">
                <label className="block rounded-3xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center cursor-pointer hover:border-slate-900 transition-all">
                  <input type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={handleFileChange} />
                  <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-900">
                    <FileText className="w-6 h-6" />
                  </div>
                  <p className="text-sm font-semibold text-slate-900">
                    {resumeFile ? resumeFile.name : "Click to upload your resume"}
                  </p>
                  <p className="text-xs text-slate-500 mt-1">PDF, DOCX, or TXT</p>
                </label>

                <Button
                  onClick={handleAnalyze}
                  disabled={loading || !resumeFile}
                  className="w-full rounded-2xl bg-slate-900 hover:bg-black text-white py-4 font-bold"
                >
                  {loading ? "Parsing resume..." : "Parse & Save Resume"}
                </Button>
              </div>
            </SketchyCard>

            <SketchyCard className="p-8">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Skills</p>
                  <h2 className="text-2xl font-black text-slate-900">Extracted Keywords</h2>
                </div>
                <Badge className="bg-emerald-100 text-emerald-700 text-xs px-3 py-1.5 rounded-full">
                  {profile?.skills?.length || 0}
                </Badge>
              </div>
              <div className="mt-6 flex flex-wrap gap-2">
                {profile?.skills && profile.skills.length > 0 ? (
                  profile.skills.map((skill) => (
                    <span key={skill} className="rounded-full bg-slate-100 px-3.5 py-1.5 text-xs font-semibold text-slate-800">
                      {skill}
                    </span>
                  ))
                ) : (
                  <p className="text-slate-400 italic text-sm">No skills available yet.</p>
                )}
              </div>
            </SketchyCard>
          </div>
        </div>

        {/* Experience & Projects (strictly genuine extracted or user-entered) */}
        <div className="grid gap-6 xl:grid-cols-2">
          <SketchyCard className="p-8">
            <div className="flex items-center justify-between mb-6">
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Experience</p>
                <h2 className="text-2xl font-black text-slate-900">Work History</h2>
              </div>
              <Badge className="bg-slate-100 text-slate-900 text-xs px-3 py-1.5 rounded-full">
                {profile?.experience?.length || 0} roles
              </Badge>
            </div>
            <div className="space-y-4">
              {profile?.experience && profile.experience.length > 0 ? (
                profile.experience.map((exp, idx) => (
                  <div key={`${exp.role}-${idx}`} className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-base font-black text-slate-900">{exp.role}</h3>
                        <p className="text-xs text-slate-500 font-semibold">
                          {exp.company || "Company unavailable"}
                        </p>
                      </div>
                      <span className="text-xs font-semibold text-slate-500">
                        {exp.period || "Dates unavailable"}
                      </span>
                    </div>
                    {exp.description && <p className="text-sm text-slate-600 leading-relaxed whitespace-pre-line">{exp.description}</p>}
                  </div>
                ))
              ) : (
                <p className="text-slate-400 italic text-sm">No work experience extracted or added yet.</p>
              )}
            </div>
          </SketchyCard>

          <SketchyCard className="p-8">
            <div className="flex items-center justify-between mb-6">
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-slate-400">Projects</p>
                <h2 className="text-2xl font-black text-slate-900">Portfolio & Work</h2>
              </div>
              <Badge className="bg-slate-100 text-slate-900 text-xs px-3 py-1.5 rounded-full">
                {profile?.projects?.length || 0}
              </Badge>
            </div>
            <div className="space-y-4">
              {profile?.projects && profile.projects.length > 0 ? (
                profile.projects.map((project, idx) => (
                  <div key={`${project.title}-${idx}`} className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-5">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-base font-black text-slate-900">{project.title}</h3>
                      {project.period && (
                        <span className="text-xs font-semibold text-slate-500">{project.period}</span>
                      )}
                    </div>
                    {project.description && (
                      <p className="text-sm text-slate-600 leading-relaxed whitespace-pre-line">{project.description}</p>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-slate-400 italic text-sm">No projects extracted or added yet.</p>
              )}
            </div>
          </SketchyCard>
        </div>
      </div>
    </SketchyDashboardLayout>
  )
}
