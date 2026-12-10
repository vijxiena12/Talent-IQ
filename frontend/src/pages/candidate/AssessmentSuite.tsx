import { useState, useRef, useEffect } from "react"
import { motion, AnimatePresence } from "framer-motion"
import {
  BrainCircuit,
  ShieldCheck,
  Mic,
  Video,
  FileText,
  CheckCircle2,
  ArrowRight,
  Loader2,
  AlertCircle,
  Volume2,
  Code2,
  Play,
  RotateCcw,
  Target,
  RefreshCw,
  AlertTriangle,
} from "lucide-react"
import Editor from "@monaco-editor/react"
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/layout/sidebar"
import { AppSidebar } from "@/components/layout/app-sidebar"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { Badge } from "@/components/ui/badge"
import { Separator } from "@/components/ui/separator"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Label } from "@/components/ui/label"
import { ATSCard } from "@/components/ui/ATSCard"
import { api } from "@/lib/api"
import { ProctorStream } from "@/components/interview/ProctorStream"
import { SquiggleFilter, GraphPaper } from "@/components/ui/Sketchy"

type Step = "workspace" | "setup" | "interview" | "test" | "report"

export default function AssessmentSuite() {
  const [step, setStep] = useState<Step>("workspace")
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [resumeId, setResumeId] = useState<number | null>(null)
  const [assessmentData, setAssessmentData] = useState<any>(null)
  const [interviewAnswers, setInterviewAnswers] = useState<any[]>([])
  const [liveSuspicionScore, setLiveSuspicionScore] = useState<number>(0)
  const [browserAlert, setBrowserAlert] = useState<string | null>(null)
  const [integrityEventCount, setIntegrityEventCount] = useState<number>(0)

  const handleScreeningComplete = (data: any, sid: string, rid?: number) => {
    setAssessmentData(data)
    setSessionId(sid)
    if (rid) setResumeId(rid)
    setLiveSuspicionScore(0)
    setIntegrityEventCount(0)
    setBrowserAlert(null)
    setStep("setup")
  }

  const handleInterviewComplete = (answers: any[]) => {
    setInterviewAnswers(answers)
    setStep("test")
  }

  // Log browser integrity events (tab switch, window blur, copy/paste) during interview and test
  useEffect(() => {
    if ((step !== "interview" && step !== "test") || !sessionId) return

    let lastLoggedAt = 0
    const sendBrowserEvent = async (eventType: string, message: string, increment = 5) => {
      const now = Date.now()
      if (now - lastLoggedAt < 1500) return
      lastLoggedAt = now

      setBrowserAlert(`${eventType}: ${message}`)
      setIntegrityEventCount((c) => c + 1)
      try {
        const res = await api.post("/proctor/event", {
          session_id: sessionId,
          event_type: eventType,
          message,
          score_increment: increment,
        })
        if (typeof res.data?.suspicion_score === "number") {
          setLiveSuspicionScore(res.data.suspicion_score)
        }
      } catch (err) {
        console.warn("Failed to record browser proctor event:", err)
      }
    }

    const onVisibilityChange = () => {
      if (document.hidden) {
        sendBrowserEvent("Tab Switch", "Candidate switched away from the assessment tab.", 6)
      }
    }
    const onWindowBlur = () => {
      sendBrowserEvent("Focus Lost", "Assessment browser window lost focus.", 4)
    }
    const onCopy = () => {
      sendBrowserEvent("Copy Attempt", "Copy shortcut/action detected during assessment.", 5)
    }
    const onPaste = () => {
      sendBrowserEvent("Paste Attempt", "Paste shortcut/action detected during assessment.", 5)
    }

    document.addEventListener("visibilitychange", onVisibilityChange)
    window.addEventListener("blur", onWindowBlur)
    document.addEventListener("copy", onCopy)
    document.addEventListener("paste", onPaste)

    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange)
      window.removeEventListener("blur", onWindowBlur)
      document.removeEventListener("copy", onCopy)
      document.removeEventListener("paste", onPaste)
    }
  }, [step, sessionId])

  const renderStep = () => {
    switch (step) {
      case "workspace":
        return <WorkspaceStep onComplete={handleScreeningComplete} />
      case "setup":
        return <SetupStep onStart={() => setStep("interview")} />
      case "interview":
        return (
          <InterviewStep
            sessionId={sessionId!}
            data={assessmentData}
            onComplete={handleInterviewComplete}
            onSuspicionUpdate={setLiveSuspicionScore}
          />
        )
      case "test":
        return (
          <TestStep
            sessionId={sessionId!}
            data={assessmentData}
            resumeId={resumeId}
            interviewAnswers={interviewAnswers}
            liveSuspicionScore={liveSuspicionScore}
            onSuspicionUpdate={setLiveSuspicionScore}
            onComplete={() => setStep("report")}
          />
        )
      case "report":
        return <ReportStep sessionId={sessionId!} onReset={() => setStep("workspace")} />
      default:
        return null
    }
  }

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="bg-[#f8efe2] relative overflow-hidden">
        <SquiggleFilter />
        <GraphPaper />

        <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-2 bg-[#f8efe2]/95 backdrop-blur-sm px-4 border-b-2 border-slate-900/20">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-2 h-4 bg-slate-900/20" />
          <div className="flex-1">
            <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wider font-mono">AI Proctored Assessment</h2>
          </div>
          <div className="flex items-center gap-2">
            {(step === "interview" || step === "test") && (
              <Badge variant="outline" className="bg-white text-slate-800 border-slate-300 font-bold text-xs">
                Browser Flags: {integrityEventCount}
              </Badge>
            )}
            <Badge className="bg-slate-900 text-white font-bold text-xs uppercase tracking-widest rounded-lg border-2 border-slate-900">
              {step.replace("_", " ")}
            </Badge>
          </div>
        </header>

        <main className="p-6 md:p-10 lg:p-12 w-full max-w-[1600px] mx-auto min-h-[calc(100svh-4rem)] relative z-10">
          {browserAlert && (step === "interview" || step === "test") && (
            <div className="mb-6 rounded-2xl border-2 border-amber-400 bg-amber-50 px-5 py-3 flex items-center justify-between gap-4 text-amber-900">
              <div className="flex items-center gap-3 text-sm font-semibold">
                <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
                <span>Integrity notice recorded: {browserAlert}</span>
              </div>
              <Button size="sm" variant="ghost" onClick={() => setBrowserAlert(null)} className="text-xs font-bold">
                Dismiss
              </Button>
            </div>
          )}

          <AnimatePresence mode="wait">
            <motion.div
              key={step}
              initial={{ opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -20 }}
              transition={{ duration: 0.3 }}
              className="w-full h-full"
            >
              {renderStep()}
            </motion.div>
          </AnimatePresence>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}

// --- STEP 1: WORKSPACE ---
function WorkspaceStep({ onComplete }: { onComplete: (data: any, sid: string, rid?: number) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [jd, setJd] = useState("")
  const [title, setTitle] = useState("")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleRun = async () => {
    if (!file || !jd.trim()) {
      setError("Please upload your resume and paste the job description first.")
      return
    }

    setLoading(true)
    setError(null)
    try {
      const formData = new FormData()
      formData.append("resume", file)
      formData.append("jd_text", jd)
      formData.append("job_title", title || "Target Role")

      const userStr = localStorage.getItem("user")
      if (userStr) {
        const user = JSON.parse(userStr)
        formData.append("candidate_email", user.email)
      }

      const response = await api.post("/screen", formData)
      const data = response.data.data
      const sid = response.data.session_id
      const rid = response.data.resume_id
      onComplete(data, sid, rid)
    } catch (err: any) {
      console.error("Error during screening analysis:", err)
      setError(err.response?.data?.detail || err.message || "Assessment screening failed.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div className="text-center space-y-2">
        <h1 className="text-4xl font-extrabold text-slate-900 tracking-tight">Candidate Workspace</h1>
        <p className="text-slate-500 font-medium">To begin the assessment, upload your resume (.pdf, .docx, or .txt) and paste the target job description.</p>
      </div>

      {error && (
        <div className="rounded-2xl border-2 border-rose-300 bg-rose-50 px-5 py-4 flex items-center gap-3 text-sm font-semibold text-rose-800">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <Card className="p-8 border-slate-200 shadow-xl shadow-slate-200/40 rounded-[2rem] bg-white overflow-hidden relative">
        <div className="space-y-6">
          <div className="space-y-2">
            <label className="text-sm font-bold text-slate-700 uppercase tracking-wider">Candidate Resume</label>
            <div className="border-2 border-dashed border-slate-200 rounded-2xl p-10 text-center hover:border-red-400 hover:bg-slate-50/50 transition-all cursor-pointer group">
              <input type="file" accept=".pdf,.docx,.txt" className="hidden" id="resume-upload" onChange={(e) => setFile(e.target.files?.[0] || null)} />
              <label htmlFor="resume-upload" className="cursor-pointer space-y-4 block">
                <div className="w-16 h-16 bg-red-50 text-red-600 rounded-2xl flex items-center justify-center mx-auto group-hover:scale-110 transition-transform">
                  <FileText className="w-8 h-8" />
                </div>
                <div>
                  <p className="font-bold text-slate-900">{file ? file.name : "Click to upload resume"}</p>
                  <p className="text-xs text-slate-400 uppercase font-bold tracking-widest mt-1">PDF, DOCX or TXT (Max 10MB)</p>
                </div>
              </label>
            </div>
          </div>

          <div className="grid md:grid-cols-2 gap-6">
            <div className="space-y-2">
              <label className="text-sm font-bold text-slate-700 uppercase tracking-wider">Target Job Title</label>
              <Input placeholder="e.g. Senior Frontend Developer" value={title} onChange={(e) => setTitle(e.target.value)} className="rounded-xl" />
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-sm font-bold text-slate-700 uppercase tracking-wider">Job Description</label>
            <textarea
              placeholder="Paste the job description requirements here..."
              className="w-full h-40 p-4 rounded-2xl border border-slate-200 focus:ring-2 focus:ring-red-500/20 focus:border-red-500 outline-none transition-all resize-none font-medium text-slate-600"
              value={jd}
              onChange={(e) => setJd(e.target.value)}
            />
          </div>

          <Button
            className="w-full bg-red-600 hover:bg-red-700 text-white font-bold py-8 rounded-2xl shadow-lg shadow-red-200 gap-2 text-lg"
            onClick={handleRun}
            disabled={loading || !file || !jd.trim()}
          >
            {loading ? <Loader2 className="w-6 h-6 animate-spin" /> : <ArrowRight className="w-6 h-6" />}
            {loading ? "Analyzing Requirements..." : "Proceed to Device Check"}
          </Button>
        </div>
      </Card>
    </div>
  )
}

// --- STEP 2: SETUP (Real camera/mic permission check + Proctoring Disclosure & Consent) ---
type DeviceState = "checking" | "granted" | "denied" | "unavailable"

function SetupStep({ onStart }: { onStart: () => void }) {
  const previewVideoRef = useRef<HTMLVideoElement>(null)
  const [camState, setCamState] = useState<DeviceState>("checking")
  const [micState, setMicState] = useState<DeviceState>("checking")
  const [deviceMessage, setDeviceMessage] = useState<string | null>(null)
  const [consentAccepted, setConsentAccepted] = useState(false)

  const checkDevices = async () => {
    setCamState("checking")
    setMicState("checking")
    setDeviceMessage(null)

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCamState("unavailable")
      setMicState("unavailable")
      setDeviceMessage("Browser mediaDevices API is unavailable in this environment.")
      return
    }

    let videoStream: MediaStream | null = null
    try {
      videoStream = await navigator.mediaDevices.getUserMedia({ video: true })
      setCamState("granted")
      if (previewVideoRef.current) {
        previewVideoRef.current.srcObject = videoStream
      }
    } catch (err: any) {
      setCamState(err?.name === "NotFoundError" ? "unavailable" : "denied")
      setDeviceMessage("Camera access was denied or no camera was detected.")
    }

    try {
      const audioStream = await navigator.mediaDevices.getUserMedia({ audio: true })
      setMicState("granted")
      audioStream.getTracks().forEach((t) => t.stop())
    } catch (err: any) {
      setMicState(err?.name === "NotFoundError" ? "unavailable" : "denied")
      setDeviceMessage((prev) =>
        prev ? `${prev} Microphone permission is also unavailable.` : "Microphone access was denied or no microphone was found."
      )
    }
  }

  useEffect(() => {
    checkDevices()
    return () => {
      if (previewVideoRef.current?.srcObject) {
        const s = previewVideoRef.current.srcObject as MediaStream
        s.getTracks().forEach((t) => t.stop())
      }
    }
  }, [])

  const renderBadge = (state: DeviceState) => {
    if (state === "checking") return <Badge variant="outline">Checking...</Badge>
    if (state === "granted") return <Badge className="bg-emerald-100 text-emerald-800">Granted</Badge>
    if (state === "unavailable") return <Badge className="bg-amber-100 text-amber-800">Not Detected</Badge>
    return <Badge className="bg-rose-100 text-rose-800">Permission Denied</Badge>
  }

  return (
    <div className="max-w-2xl mx-auto space-y-8 py-8">
      <div className="text-center space-y-3">
        <div className="w-20 h-20 bg-emerald-100 text-emerald-600 rounded-3xl flex items-center justify-center mx-auto shadow-sm">
          <ShieldCheck className="w-10 h-10" />
        </div>
        <h1 className="text-4xl font-extrabold text-slate-900 tracking-tight">Proctoring & Device Check</h1>
        <p className="text-slate-600 leading-relaxed font-medium text-sm">
          Please verify your camera and microphone permissions and review what is monitored during this assessment.
        </p>
      </div>

      <div className="grid sm:grid-cols-2 gap-4">
        <Card className="p-5 border-slate-200 rounded-2xl flex items-center justify-between gap-3 bg-white">
          <div className="flex items-center gap-3">
            <Video className="w-6 h-6 text-red-600" />
            <div className="text-left">
              <p className="text-sm font-bold text-slate-900">Camera</p>
              <p className="text-xs text-slate-500">Webcam feed check</p>
            </div>
          </div>
          {renderBadge(camState)}
        </Card>
        <Card className="p-5 border-slate-200 rounded-2xl flex items-center justify-between gap-3 bg-white">
          <div className="flex items-center gap-3">
            <Mic className="w-6 h-6 text-red-600" />
            <div className="text-left">
              <p className="text-sm font-bold text-slate-900">Microphone</p>
              <p className="text-xs text-slate-500">Voice response input</p>
            </div>
          </div>
          {renderBadge(micState)}
        </Card>
      </div>

      {camState === "granted" && (
        <div className="rounded-2xl overflow-hidden bg-black aspect-video max-h-56 mx-auto border-2 border-slate-200">
          <video ref={previewVideoRef} autoPlay muted playsInline className="w-full h-full object-cover scale-x-[-1]" />
        </div>
      )}

      {deviceMessage && (
        <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 flex items-center justify-between gap-3 text-xs text-amber-900">
          <span className="font-semibold">{deviceMessage} You may still type responses if microphone is unavailable.</span>
          <Button type="button" size="sm" variant="outline" onClick={checkDevices} className="shrink-0 gap-1.5 bg-white">
            <RefreshCw className="w-3.5 h-3.5" />
            Recheck
          </Button>
        </div>
      )}

      {/* Clear Proctoring Disclosure & Consent */}
      <Card className="p-6 border-2 border-slate-900 rounded-3xl bg-white space-y-4 text-left">
        <h3 className="text-sm font-black uppercase tracking-wider text-slate-900">Proctoring Disclosure & Consent</h3>
        <ul className="space-y-2 text-xs text-slate-600 list-disc pl-5 leading-relaxed">
          <li>Periodic webcam frames (every 2s) are analyzed for gaze direction, posture, phone presence, and multiple people.</li>
          <li>Browser integrity checks record tab switches, window focus changes, and copy/paste activity into the session log.</li>
          <li>Voice speech-to-text transcripts are processed locally in your browser and remain editable before submission.</li>
        </ul>
        <label className="flex items-start gap-3 pt-2 cursor-pointer">
          <input
            type="checkbox"
            checked={consentAccepted}
            onChange={(e) => setConsentAccepted(e.target.checked)}
            className="mt-1 h-4 w-4 accent-slate-900"
          />
          <span className="text-sm font-semibold text-slate-800">
            I understand and consent to webcam proctoring and browser integrity monitoring for this session.
          </span>
        </label>
      </Card>

      <Button
        onClick={onStart}
        disabled={!consentAccepted || camState === "checking"}
        className="w-full bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white font-bold py-7 rounded-2xl text-lg shadow-xl shadow-slate-200"
      >
        Start Proctored Session
      </Button>
    </div>
  )
}

// --- STEP 3: INTERVIEW (Append STT transcripts + editable textarea + unsupported warning) ---
function InterviewStep({
  sessionId,
  data,
  onComplete,
  onSuspicionUpdate,
}: {
  sessionId: string
  data: any
  onComplete: (answers: any[]) => void
  onSuspicionUpdate: (score: number) => void
}) {
  const [currentQIdx, setCurrentQIdx] = useState(0)
  const [input, setInput] = useState("")
  const [isListening, setIsListening] = useState(false)
  const [ttsEnabled] = useState(true)
  const [answers, setAnswers] = useState<any[]>([])
  const [speechWarning, setSpeechWarning] = useState<string | null>(null)
  const recognitionRef = useRef<any>(null)

  const sttSupported =
    typeof window !== "undefined" && ("SpeechRecognition" in window || "webkitSpeechRecognition" in window)

  const allQs = [
    ...(data.interview_questions?.technical || []),
    ...(data.interview_questions?.behavioral || []),
    ...(data.interview_questions?.scenario_based || []),
  ]

  useEffect(() => {
    if (!sttSupported) {
      setSpeechWarning(
        "Voice speech recognition (SpeechRecognition API) is not supported in this browser. Please type your answers directly below."
      )
    }
  }, [sttSupported])

  useEffect(() => {
    if (allQs.length > 0 && ttsEnabled) {
      speakText(allQs[currentQIdx])
    }
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop()
        } catch {
          // ignore cleanup error
        }
      }
    }
  }, [currentQIdx])

  const speakText = (text: string) => {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel()
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.rate = 1
      utterance.pitch = 1
      window.speechSynthesis.speak(utterance)
    }
  }

  const startSTT = () => {
    if (!sttSupported) {
      setSpeechWarning(
        "Voice speech recognition is unavailable in this browser. Use the editable response box below to type your answer."
      )
      return
    }
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    const recognition = new SpeechRecognition()
    recognitionRef.current = recognition
    recognition.continuous = true
    recognition.interimResults = false

    recognition.onstart = () => {
      setIsListening(true)
      setSpeechWarning(null)
    }
    recognition.onend = () => setIsListening(false)
    recognition.onerror = (evt: any) => {
      setIsListening(false)
      setSpeechWarning(`Voice capture error (${evt?.error || "unknown"}). You can continue typing or editing below.`)
    }
    recognition.onresult = (event: any) => {
      let appendedChunk = ""
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal) {
          appendedChunk += " " + event.results[i][0].transcript
        }
      }
      const cleaned = appendedChunk.trim()
      if (cleaned) {
        // Append new transcript segment instead of overwriting existing text
        setInput((prev) => (prev.trim() ? `${prev.trimEnd()} ${cleaned}` : cleaned))
      }
    }
    recognition.start()
  }

  const stopSTT = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        // ignore stop error
      }
    }
    setIsListening(false)
  }

  const handleNext = () => {
    stopSTT()
    const updatedAnswers = [...answers]
    updatedAnswers[currentQIdx] = {
      question: allQs[currentQIdx],
      answer: input.trim(),
    }

    if (currentQIdx < allQs.length - 1) {
      setAnswers(updatedAnswers)
      setCurrentQIdx(currentQIdx + 1)
      setInput("")
    } else {
      setAnswers(updatedAnswers)
      onComplete(updatedAnswers)
    }
  }

  return (
    <div className="grid lg:grid-cols-5 gap-8 min-h-[calc(100svh-12rem)]">
      {/* Left: Monitoring & Vocal */}
      <div className="lg:col-span-2 space-y-6 flex flex-col">
        <div className="flex-1">
          <ProctorStream
            sessionId={sessionId}
            onStatsUpdate={(s) => {
              if (typeof s?.suspicion_score === "number") {
                onSuspicionUpdate(s.suspicion_score)
              }
            }}
          />
        </div>
        <Card className="p-6 border-slate-200 rounded-3xl bg-white space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-slate-900 flex items-center gap-2">
              <Mic className="w-4 h-4 text-red-600" />
              Voice Transcript Input
            </h3>
            <Badge variant="outline" className={isListening ? "bg-rose-50 text-rose-600 border-rose-100" : ""}>
              {isListening ? "Listening..." : sttSupported ? "Ready" : "Unavailable"}
            </Badge>
          </div>

          {speechWarning && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900">
              {speechWarning}
            </div>
          )}

          <div className="flex items-center gap-3">
            <Button
              type="button"
              onClick={isListening ? stopSTT : startSTT}
              disabled={!sttSupported}
              className={`flex-1 h-14 rounded-2xl font-bold transition-all ${
                isListening ? "bg-rose-600 hover:bg-rose-700" : "bg-red-600 hover:bg-red-700"
              } text-white`}
            >
              {isListening ? "Stop Recording (Appends Text)" : "Dictate Response"}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="icon"
              className="h-14 w-14 rounded-2xl border-2"
              onClick={() => speakText(allQs[currentQIdx])}
              title="Replay question audio"
            >
              <Volume2 className="w-6 h-6 text-red-600" />
            </Button>
          </div>
          <p className="text-[11px] font-semibold text-slate-500 text-center">
            Voice dictation appends to your draft. Review and edit your answer before continuing.
          </p>
        </Card>
      </div>

      {/* Right: Question & Editable Transcript Area */}
      <Card className="lg:col-span-3 flex flex-col border-slate-200 rounded-[2.5rem] overflow-hidden bg-white shadow-2xl shadow-slate-200/40 border-2 border-red-100">
        <div className="p-8 border-b border-slate-100 bg-red-50/30 flex items-center justify-between">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-red-600 text-white flex items-center justify-center shadow-lg shadow-red-200">
              <BrainCircuit className="w-7 h-7" />
            </div>
            <div>
              <h3 className="text-xl font-bold text-slate-900">AI Interviewer</h3>
              <p className="text-xs text-red-500 font-bold uppercase tracking-widest">
                Question {currentQIdx + 1} of {allQs.length}
              </p>
            </div>
          </div>
          <Progress value={((currentQIdx + 1) / Math.max(allQs.length, 1)) * 100} className="w-32 h-2" />
        </div>

        <div className="flex-1 p-8 md:p-10 flex flex-col justify-center items-center text-center space-y-6">
          <AnimatePresence mode="wait">
            <motion.div
              key={currentQIdx}
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 1.05 }}
              className="space-y-4 max-w-2xl"
            >
              <h2 className="text-2xl md:text-3xl font-black text-slate-900 leading-tight">{allQs[currentQIdx]}</h2>
              <div className="w-20 h-1 bg-red-500 mx-auto rounded-full opacity-20" />
            </motion.div>
          </AnimatePresence>
        </div>

        <div className="p-6 md:p-8 bg-slate-50 border-t border-slate-100 space-y-4">
          <div className="flex items-center justify-between">
            <label className="text-xs font-bold uppercase tracking-wider text-slate-500">
              Your Answer (Editable Transcript)
            </label>
            <span className="text-xs text-slate-400">{input.trim().length} characters</span>
          </div>
          <textarea
            rows={4}
            placeholder="Dictate using microphone or type/edit your full response here..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            className="w-full rounded-2xl border-2 border-slate-200 bg-white p-4 text-base text-slate-800 focus:border-red-500 focus:outline-none resize-y"
          />
          <div className="flex justify-end">
            <Button
              onClick={handleNext}
              disabled={!input.trim()}
              className="h-12 px-8 bg-slate-900 hover:bg-black text-white rounded-xl font-bold"
            >
              {currentQIdx < allQs.length - 1 ? "Next Question" : "Finish Interview"}
              <ArrowRight className="w-4 h-4 ml-2" />
            </Button>
          </div>
        </div>
      </Card>
    </div>
  )
}

// --- STEP 4: SKILLS ASSESSMENT (Visible submission failures, never navigate silently on error) ---
function TestStep({
  sessionId,
  data,
  resumeId,
  interviewAnswers,
  liveSuspicionScore,
  onSuspicionUpdate,
  onComplete,
}: {
  sessionId: string
  data: any
  resumeId: number | null
  interviewAnswers: any[]
  liveSuspicionScore: number
  onSuspicionUpdate: (score: number) => void
  onComplete: () => void
}) {
  const [answers, setAnswers] = useState<Record<number, string>>({} as Record<number, string>)
  const [language, setLanguage] = useState(data.assessment?.dsa?.language || "python")
  const [codeSolution, setCodeSolution] = useState("")
  const [solutions, setSolutions] = useState<Record<string, string>>({})
  const [codeOutput, setCodeOutput] = useState<any>(null)
  const [codeLoading, setCodeLoading] = useState(false)
  const [isFinalizing, setIsFinalizing] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const assessment = data.assessment
  if (!assessment) return <div className="text-center p-12">No assessment data found.</div>

  useEffect(() => {
    if (assessment.dsa) {
      const base =
        language === "cpp"
          ? assessment.dsa.cpp_base_code || assessment.dsa.base_code || ""
          : assessment.dsa.python_base_code || assessment.dsa.base_code || ""
      setCodeSolution(solutions[language] !== undefined ? solutions[language] : base)
    }
  }, [language, assessment.dsa])

  const handleCodeChange = (val: string) => {
    setCodeSolution(val)
    setSolutions((prev) => ({ ...prev, [language]: val }))
  }

  const runCode = async () => {
    setCodeLoading(true)
    try {
      const res = await api.post(`/code/execute`, {
        code: codeSolution,
        language: language,
        test_cases: assessment.dsa?.test_cases || [{ input: "", expected: "" }],
      })
      setCodeOutput(res.data)
    } catch (err: any) {
      setCodeOutput({ success: false, error: err.response?.data?.detail || err.message })
    } finally {
      setCodeLoading(false)
    }
  }

  const handleFinalize = async () => {
    setIsFinalizing(true)
    setSubmitError(null)
    try {
      let correct = 0
      assessment.mcqs.forEach((q: any) => {
        if (answers[q.id] === q.options[q.correct_idx]) {
          correct++
        }
      })
      const mcqScore = assessment.mcqs.length > 0 ? (correct / assessment.mcqs.length) * 100 : 0
      const computedIntegrity = Math.max(0, Math.min(100, 100 - liveSuspicionScore))

      await api.post(`/individual/submit-assessment`, {
        session_id: sessionId,
        interview_answers: interviewAnswers || [],
        resume_id: resumeId || 1,
        mcq_score: mcqScore,
        dsa_code: codeSolution,
        dsa_feedback: codeOutput || { success: false, not_run: true, test_results: [] },
        integrity_score: computedIntegrity,
      })

      onComplete()
    } catch (err: any) {
      console.error("Assessment submission failed:", err)
      const detail = err.response?.data?.detail || err.message || "Network or server error."
      setSubmitError(`Submission failed: ${detail}. Your answers are preserved—please review and retry.`)
    } finally {
      setIsFinalizing(false)
    }
  }

  return (
    <div className="grid lg:grid-cols-3 gap-8 pb-10">
      {/* Monitoring Sidebar */}
      <div className="lg:col-span-1 space-y-6">
        <ProctorStream
          sessionId={sessionId}
          onStatsUpdate={(s) => {
            if (typeof s?.suspicion_score === "number") {
              onSuspicionUpdate(Math.max(liveSuspicionScore, s.suspicion_score))
            }
          }}
        />
        <Card className="p-8 border-slate-200 rounded-[2.5rem] bg-slate-900 text-white space-y-6 shadow-2xl">
          <div className="w-12 h-12 bg-emerald-500/10 text-emerald-400 rounded-2xl flex items-center justify-center">
            <ShieldCheck className="w-7 h-7" />
          </div>
          <div className="space-y-2">
            <h3 className="text-lg font-bold">Integrity Guard</h3>
            <p className="text-sm text-slate-400 leading-relaxed">
              Webcam proctoring and browser tab/focus/copy-paste detection are active for this session.
            </p>
          </div>
          <div className="pt-4 border-t border-white/10">
            <div className="flex justify-between text-xs font-bold uppercase tracking-widest text-slate-400 mb-2">
              <span>Live Integrity</span>
              <span className="text-emerald-400">{Math.max(0, Math.round(100 - liveSuspicionScore))}%</span>
            </div>
            <div className="h-1.5 w-full bg-white/10 rounded-full overflow-hidden">
              <div
                className="h-full bg-emerald-500 transition-all"
                style={{ width: `${Math.max(0, Math.min(100, 100 - liveSuspicionScore))}%` }}
              />
            </div>
          </div>
        </Card>
      </div>

      {/* Test Area */}
      <div className="lg:col-span-2 space-y-8">
        {assessment.is_fallback && (
          <div className="p-4 rounded-2xl bg-amber-50 border-2 border-amber-300 flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-amber-600 mt-0.5 shrink-0" />
            <div>
              <p className="text-sm font-bold text-amber-900">Static Fallback Assessment</p>
              <p className="text-xs text-amber-700 mt-0.5">
                {assessment.fallback_reason || "Local AI question generator was unavailable; showing standardized assessment questions."}
              </p>
            </div>
          </div>
        )}

        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <h2 className="text-2xl font-black text-slate-900 flex items-center gap-3">Part 1: Technical MCQs</h2>
            <Badge className="bg-red-100 text-red-700">{assessment.mcqs.length} Questions</Badge>
          </div>

          <div className="space-y-4">
            {assessment.mcqs.map((q: any) => (
              <Card key={q.id} className="p-8 border-slate-200 rounded-[2rem] bg-white shadow-sm hover:shadow-md transition-all border-2 hover:border-red-100">
                <p className="font-bold text-slate-800 text-lg mb-6 leading-relaxed">
                  {q.id}. {q.question}
                </p>
                <RadioGroup
                  onValueChange={(val) => setAnswers((prev) => ({ ...prev, [q.id]: val }))}
                  className="grid grid-cols-1 md:grid-cols-2 gap-3"
                >
                  {q.options.map((opt: string, idx: number) => (
                    <div
                      key={idx}
                      className={`flex items-center space-x-3 p-4 rounded-2xl border-2 transition-all ${
                        answers[q.id] === opt ? "bg-red-50 border-red-200" : "bg-white border-slate-100 hover:border-slate-200"
                      }`}
                    >
                      <RadioGroupItem value={opt} id={`q-${q.id}-${idx}`} />
                      <Label htmlFor={`q-${q.id}-${idx}`} className="flex-1 cursor-pointer font-bold text-slate-700">
                        {opt}
                      </Label>
                    </div>
                  ))}
                </RadioGroup>
              </Card>
            ))}
          </div>
        </div>

        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <h2 className="text-2xl font-black text-slate-900 flex items-center gap-3">Part 2: Coding Solution</h2>
            <div className="flex gap-2">
              <Button
                variant={language === "python" ? "default" : "outline"}
                size="sm"
                onClick={() => setLanguage("python")}
                className={language === "python" ? "bg-red-600" : ""}
              >
                Python
              </Button>
              <Button
                variant={language === "cpp" ? "default" : "outline"}
                size="sm"
                onClick={() => setLanguage("cpp")}
                className={language === "cpp" ? "bg-red-600" : ""}
              >
                C++
              </Button>
            </div>
          </div>

          <Card className="p-8 border-slate-200 rounded-[2.5rem] bg-slate-900 text-slate-300 relative overflow-hidden group border-4 border-slate-800">
            <div className="relative z-10 space-y-4">
              <div className="flex items-center justify-between">
                <Badge className="bg-red-500 text-white font-bold px-4 py-1">{assessment.dsa.title}</Badge>
                <Code2 className="w-6 h-6 text-slate-700" />
              </div>
              {assessment.dsa.description && <p className="text-sm text-slate-300">{assessment.dsa.description}</p>}
              <div className="bg-black/50 p-6 rounded-2xl font-mono text-sm text-red-300 border border-white/5 whitespace-pre-wrap">
                {language === "cpp"
                  ? assessment.dsa.cpp_base_code || assessment.dsa.base_code
                  : assessment.dsa.python_base_code || assessment.dsa.base_code}
              </div>
            </div>
          </Card>

          <div className="space-y-4">
            <div className="rounded-[2rem] overflow-hidden border-2 border-slate-200 shadow-xl">
              <Editor
                height="400px"
                language={language === "cpp" ? "cpp" : "python"}
                theme="vs-dark"
                value={codeSolution}
                onChange={(value) => handleCodeChange(value || "")}
                options={{
                  minimap: { enabled: false },
                  fontSize: 16,
                  padding: { top: 20 },
                  fontWeight: "bold",
                }}
              />
            </div>
            <div className="flex gap-4">
              <Button
                onClick={runCode}
                disabled={codeLoading || !codeSolution}
                className="flex-1 bg-emerald-600 hover:bg-emerald-700 h-16 rounded-2xl text-lg font-bold shadow-lg shadow-emerald-100"
              >
                {codeLoading ? <Loader2 className="w-5 h-5 animate-spin mr-2" /> : <Play className="w-5 h-5 mr-2" />}
                Run Tests
              </Button>
              <Button
                variant="outline"
                className="h-16 px-8 rounded-2xl border-2 font-bold"
                onClick={() => {
                  const base =
                    language === "cpp"
                      ? assessment.dsa.cpp_base_code || assessment.dsa.base_code || ""
                      : assessment.dsa.python_base_code || assessment.dsa.base_code || ""
                  handleCodeChange(base)
                }}
              >
                <RotateCcw className="w-5 h-5" />
              </Button>
            </div>
            {codeOutput && (
              <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
                <Card
                  className={`p-6 rounded-3xl ${
                    codeOutput.success && codeOutput.all_passed ? "bg-emerald-50 border-emerald-200" : "bg-rose-50 border-rose-200"
                  } border-2`}
                >
                  <p className={`font-bold ${codeOutput.success && codeOutput.all_passed ? "text-emerald-700" : "text-rose-700"}`}>
                    {codeOutput.success && codeOutput.all_passed
                      ? "All test cases passed!"
                      : codeOutput.success
                      ? "Some test cases failed."
                      : `Error: ${codeOutput.error}`}
                  </p>

                  {codeOutput.test_results && codeOutput.test_results.length > 0 && (
                    <div className="mt-4 space-y-2 font-mono text-xs">
                      {codeOutput.test_results.map((tr: any, idx: number) => (
                        <div
                          key={idx}
                          className={`p-3 rounded-xl border flex items-center justify-between ${
                            tr.passed ? "bg-emerald-100/30 border-emerald-200 text-emerald-800" : "bg-rose-100/30 border-rose-200 text-rose-800"
                          }`}
                        >
                          <div>
                            <span className="font-bold">Test #{idx + 1}:</span> Input: <code>{tr.input}</code> | Expected:{" "}
                            <code>{tr.expected}</code> | Actual: <code>{tr.actual}</code>
                          </div>
                          <span className="font-bold">{tr.passed ? "PASSED" : "FAILED"}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              </motion.div>
            )}
          </div>
        </div>

        {submitError && (
          <div className="rounded-2xl border-2 border-rose-400 bg-rose-50 p-5 flex items-start gap-3 text-rose-900">
            <AlertCircle className="w-6 h-6 text-rose-600 shrink-0 mt-0.5" />
            <div className="flex-1">
              <p className="font-bold text-sm">Could Not Submit Assessment</p>
              <p className="text-xs mt-1">{submitError}</p>
            </div>
          </div>
        )}

        <Button
          onClick={handleFinalize}
          disabled={isFinalizing}
          className="w-full bg-slate-900 hover:bg-black text-white font-bold py-10 rounded-[2.5rem] text-2xl shadow-2xl shadow-red-100 gap-4 transition-all"
        >
          {isFinalizing ? <Loader2 className="w-8 h-8 animate-spin" /> : <CheckCircle2 className="w-8 h-8 text-red-400" />}
          {submitError ? "Retry Submit & View Report" : "Finalize & View Report"}
        </Button>
      </div>
    </div>
  )
}

// --- STEP 5: FINAL REPORT ---
function ReportStep({ sessionId, onReset }: { sessionId: string; onReset: () => void }) {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    async function fetchResults() {
      try {
        const res = await api.get(`/results/${sessionId}`)
        setData(res.data)
      } catch (err: any) {
        setError(err.response?.data?.detail || "Failed to load assessment report.")
      } finally {
        setLoading(false)
      }
    }
    fetchResults()
  }, [sessionId])

  if (loading)
    return (
      <div className="flex flex-col items-center justify-center py-40 space-y-8">
        <Loader2 className="w-16 h-16 text-red-600 animate-spin" />
        <p className="font-black text-2xl text-slate-900">Compiling Evaluation...</p>
      </div>
    )

  if (error)
    return (
      <div className="max-w-xl mx-auto py-20 text-center space-y-4">
        <AlertCircle className="w-12 h-12 text-rose-600 mx-auto" />
        <h2 className="text-2xl font-black text-slate-900">Report Unavailable</h2>
        <p className="text-sm text-rose-700">{error}</p>
        <Button onClick={onReset} className="rounded-xl bg-slate-900 text-white">
          Return to Workspace
        </Button>
      </div>
    )

  const screener = data?.screener
  const assessment = screener?.assessment
  const integrityLogs = data?.integrity || []
  const scores = data?.scores || {}
  const integrityScore =
    typeof data?.integrity_score === "number"
      ? data.integrity_score
      : Math.max(0, 100 - (data?.suspicion_score ?? integrityLogs.reduce((acc: number, log: any) => acc + (log.score_increment || 0), 0)))
  const mockInterviewFeedback = data?.mock_interview_feedback || {}
  const dsaFeedback = data?.dsa_feedback || {}

  return (
    <div className="max-w-6xl mx-auto space-y-12 pb-20">
      <div className="text-center space-y-4">
        <motion.div
          initial={{ scale: 0 }}
          animate={{ scale: 1 }}
          className="w-24 h-24 bg-emerald-100 text-emerald-600 rounded-[2.5rem] flex items-center justify-center mx-auto shadow-lg shadow-emerald-100"
        >
          <CheckCircle2 className="w-12 h-12" />
        </motion.div>
        <h1 className="text-5xl font-black text-slate-900 tracking-tight">Full Candidate Assessment Report</h1>
        <p className="text-slate-500 font-medium text-lg">
          Comprehensive breakdown of technical performance, interview evaluation, and session integrity.
        </p>
      </div>

      {/* Section 1: ATS Resume Suggestions & Strengths/Weaknesses */}
      <Card className="p-10 border-slate-200 rounded-[3rem] bg-white shadow-2xl shadow-slate-200/40 space-y-8">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 bg-red-100 text-red-600 rounded-2xl flex items-center justify-center">
            <FileText className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-2xl font-black text-slate-900">Resume Analysis (ATS Based)</h2>
            <p className="text-slate-500 font-medium">Strengths, gaps, and suggestions from ATS screening</p>
          </div>
        </div>

        <div className="grid md:grid-cols-2 gap-8">
          <div className="space-y-4">
            <h3 className="text-sm font-bold text-emerald-600 uppercase tracking-widest">Strengths</h3>
            <div className="space-y-2">
              {(screener?.evaluation?.strengths || []).map((s: string, i: number) => (
                <div key={i} className="p-4 bg-emerald-50 border-2 border-emerald-100 rounded-2xl flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 mt-0.5 flex-shrink-0" />
                  <span className="text-sm font-bold text-emerald-800">{s}</span>
                </div>
              ))}
              {(screener?.evaluation?.strengths || []).length === 0 && (
                <p className="text-sm text-slate-400 italic">No strengths identified.</p>
              )}
            </div>
          </div>

          <div className="space-y-4">
            <h3 className="text-sm font-bold text-rose-600 uppercase tracking-widest">Areas for Improvement</h3>
            <div className="space-y-2">
              {(screener?.evaluation?.gaps || []).map((g: string, i: number) => (
                <div key={i} className="p-4 bg-rose-50 border-2 border-rose-100 rounded-2xl flex items-start gap-3">
                  <AlertCircle className="w-5 h-5 text-rose-600 mt-0.5 flex-shrink-0" />
                  <span className="text-sm font-bold text-rose-800">{g}</span>
                </div>
              ))}
              {(screener?.evaluation?.gaps || []).length === 0 && (
                <p className="text-sm text-slate-400 italic">No gaps identified.</p>
              )}
            </div>
          </div>
        </div>

        <div className="p-6 bg-slate-50 border-2 border-slate-100 rounded-2xl">
          <h3 className="text-sm font-bold text-slate-600 uppercase tracking-widest mb-3">Qualitative Feedback</h3>
          <p className="text-slate-700 font-medium leading-relaxed">
            {screener?.evaluation?.qualitative_feedback || "No feedback available."}
          </p>
        </div>
      </Card>

      {/* Section 2: Missing Skills vs JD */}
      <Card className="p-10 border-slate-200 rounded-[3rem] bg-white shadow-2xl shadow-slate-200/40 space-y-6">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 bg-amber-100 text-amber-600 rounded-2xl flex items-center justify-center">
            <Target className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-2xl font-black text-slate-900">Missing Skills vs Job Description</h2>
            <p className="text-slate-500 font-medium">Skills required by the JD but missing from your resume</p>
          </div>
        </div>

        <div className="grid gap-3">
          {(screener?.ats_result?.missing_skills || []).map((skill: any, i: number) => (
            <div key={i} className="p-5 bg-amber-50 border-2 border-amber-200 rounded-2xl flex items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <Badge className="bg-amber-200 text-amber-800 border-0">{skill.requirement || skill}</Badge>
                <span className="text-sm text-amber-700 font-medium">{skill.reason || "Not found in resume"}</span>
              </div>
              <Badge variant="outline" className="border-amber-300 text-amber-700">
                Add to Resume
              </Badge>
            </div>
          ))}
          {(screener?.ats_result?.missing_skills || []).length === 0 && (
            <p className="text-center text-emerald-600 font-bold py-8">
              Excellent! No missing skills - your resume covers all JD requirements.
            </p>
          )}
        </div>
      </Card>

      {/* Section 3: Technical & Interview Feedback */}
      <Card className="p-10 border-slate-200 rounded-[3rem] bg-white shadow-2xl shadow-slate-200/40 space-y-6">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 bg-purple-100 text-purple-600 rounded-2xl flex items-center justify-center">
            <Mic className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-2xl font-black text-slate-900">Technical & Interview Evaluation</h2>
            <p className="text-slate-500 font-medium">Scores computed across MCQ, DSA, and Interview responses</p>
          </div>
        </div>

        {(scores.technical_score !== undefined || scores.mcq_score !== undefined) && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 text-center">
              <p className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">Technical Score</p>
              <p className="text-2xl font-black text-slate-900 mt-1">{scores.technical_score ?? 0}%</p>
            </div>
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 text-center">
              <p className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">MCQ Score</p>
              <p className="text-2xl font-black text-slate-900 mt-1">{scores.mcq_score ?? 0}%</p>
            </div>
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 text-center">
              <p className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">DSA Score</p>
              <p className="text-2xl font-black text-slate-900 mt-1">{scores.dsa_score ?? 0}%</p>
            </div>
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 text-center">
              <p className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">Interview Score</p>
              <p className="text-2xl font-black text-slate-900 mt-1">{scores.interview_score ?? 0}%</p>
            </div>
          </div>
        )}

        <div className="space-y-6">
          <div className="p-6 bg-purple-50 border-2 border-purple-100 rounded-2xl">
            <h3 className="text-sm font-bold text-purple-600 uppercase tracking-widest mb-2">Overall Impression</h3>
            <p className="text-purple-800 font-medium leading-relaxed">
              {mockInterviewFeedback?.overall_impression || "No interview feedback available."}
            </p>
          </div>

          <div className="grid md:grid-cols-2 gap-6">
            <div className="space-y-3">
              <h3 className="text-sm font-bold text-emerald-600 uppercase tracking-widest">Interview Strengths</h3>
              {(mockInterviewFeedback?.strengths || []).map((s: string, i: number) => (
                <div key={i} className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-sm font-bold text-emerald-800">
                  {s}
                </div>
              ))}
            </div>
            <div className="space-y-3">
              <h3 className="text-sm font-bold text-rose-600 uppercase tracking-widest">Areas for Improvement</h3>
              {(mockInterviewFeedback?.areas_for_improvement || []).map((a: string, i: number) => (
                <div key={i} className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-sm font-bold text-rose-800">
                  {a}
                </div>
              ))}
            </div>
          </div>
        </div>
      </Card>

      {/* Section 4: Test Code Feedback */}
      <Card className="p-10 border-slate-200 rounded-[3rem] bg-white shadow-2xl shadow-slate-200/40 space-y-6">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 bg-emerald-100 text-emerald-600 rounded-2xl flex items-center justify-center">
            <Code2 className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-2xl font-black text-slate-900">Coding Execution Results</h2>
            <p className="text-slate-500 font-medium">Sandbox test output for your DSA solution</p>
          </div>
        </div>

        {dsaFeedback?.success !== undefined ? (
          <div className={`p-6 rounded-2xl border-2 ${dsaFeedback.all_passed ? "bg-emerald-50 border-emerald-200" : "bg-rose-50 border-rose-200"}`}>
            <h3 className={`text-lg font-black ${dsaFeedback.all_passed ? "text-emerald-800" : "text-rose-800"}`}>
              {dsaFeedback.all_passed ? "All Test Cases Passed!" : dsaFeedback.not_run ? "Code Tests Were Not Run" : "Some Tests Failed"}
            </h3>
            {!dsaFeedback.all_passed && dsaFeedback.error && <p className="text-sm text-rose-600 font-medium mt-1">{dsaFeedback.error}</p>}
          </div>
        ) : (
          <p className="text-slate-400 italic text-center py-8">No code execution data available.</p>
        )}
      </Card>

      {/* Section 5: Core Stats (ATS + Separate Integrity Events) */}
      <div className="grid lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2">
          <ATSCard
            score={screener?.ats_result?.ats_score ?? 0}
            status={screener?.evaluation?.overall_fit ?? "Good Match"}
            confidence={screener?.ats_result?.confidence ?? "High confidence"}
            recommendation="Align your resume bullets with missing JD skills and highlight quantified outcomes."
          />
        </div>

        <Card className="p-8 border-slate-200 rounded-[3rem] bg-white shadow-2xl shadow-slate-200/40 space-y-6">
          <div className="space-y-4">
            <h3 className="text-sm font-bold text-slate-400 uppercase tracking-widest">Session Integrity</h3>
            <div className="flex items-center gap-6">
              <div className={`text-6xl font-black ${integrityScore > 80 ? "text-emerald-600" : "text-rose-600"}`}>{integrityScore}%</div>
              <Badge className={`${integrityScore > 80 ? "bg-emerald-50 text-emerald-600 border-emerald-100" : "bg-rose-50 text-rose-600 border-rose-100"} border-2 px-4 py-1 text-sm`}>
                {integrityScore > 90 ? "Excellent" : integrityScore > 70 ? "Normal" : "Flagged"}
              </Badge>
            </div>
            <Progress value={integrityScore} className="h-4 bg-slate-100" />
          </div>

          <div className="rounded-2xl border border-slate-100 bg-slate-50 p-4 space-y-2 max-h-48 overflow-y-auto">
            <p className="text-xs font-bold text-slate-500 uppercase">Integrity Events ({integrityLogs.length})</p>
            {integrityLogs.length > 0 ? (
              integrityLogs.map((ev: any, idx: number) => (
                <p key={idx} className="text-xs text-slate-600">
                  • <strong>{ev.event_type || ev.status}:</strong> {ev.message}
                </p>
              ))
            ) : (
              <p className="text-xs text-slate-400">No suspicious events logged during this session.</p>
            )}
          </div>
        </Card>
      </div>

      {/* MCQ Review */}
      <Card className="mt-8 p-10 border-slate-200 rounded-[3rem] bg-white shadow-2xl shadow-slate-200/40 space-y-6">
        <h3 className="text-xl font-bold text-slate-900 flex items-center gap-3">
          <Target className="w-6 h-6 text-red-600" />
          Technical MCQ Analysis
        </h3>
        <div className="space-y-4">
          {assessment?.mcqs.map((q: any) => (
            <div key={q.id} className="p-6 rounded-3xl bg-slate-50 border-2 border-slate-100 space-y-3">
              <div className="flex items-start justify-between gap-4">
                <p className="font-bold text-slate-800">{q.question}</p>
                <Badge className="bg-white border-2">Q{q.id}</Badge>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {q.options.map((opt: string, idx: number) => (
                  <div
                    key={idx}
                    className={`text-xs p-3 rounded-xl border ${
                      idx === q.correct_idx ? "bg-emerald-50 border-emerald-200 text-emerald-700 font-bold" : "bg-white border-slate-200 text-slate-400"
                    }`}
                  >
                    {opt} {idx === q.correct_idx && "✓"}
                  </div>
                ))}
              </div>
              <p className="text-xs text-slate-500 italic bg-white p-3 rounded-xl border border-dashed">
                <span className="font-bold text-red-600 mr-2">Explanation:</span>
                {q.explanation}
              </p>
            </div>
          ))}
        </div>
      </Card>

      <div className="flex gap-4">
        <Button onClick={() => (window.location.href = "/dashboard")} className="flex-1 bg-red-600 hover:bg-red-700 h-14 rounded-2xl text-white font-bold">
          Return to Dashboard
        </Button>
        <Button onClick={onReset} variant="outline" className="flex-1 h-14 rounded-2xl border-2 font-bold">
          Re-take Assessment
        </Button>
      </div>
    </div>
  )
}
