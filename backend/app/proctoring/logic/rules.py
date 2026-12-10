import time

class BehaviorEngine:
    def __init__(self):
        self.reset()

    def analyze(self, yolo_detections, face_data, pose_data=None):
        """Analyzes frame data to update session metrics, detect suspicious behavior, and track behavioral cues."""
        current_time = time.time()
        frame_events = []
        results = {
            "eye_contact_pct": 0,
            "face_present": False,
            "phone_detected": False,
            "multiple_people": False,
            "status": "Normal",
            "alerts": [],
            "new_events": [],
            "behavior": {
                "confidence_level": "unknown",
                "posture_score": 0,
                "fidgeting_rate": 0,
                "body_language_cues": [],
                "leaning": "unknown"
            }
        }

        def record_event(msg: str, inc: int):
            added = self._add_log(msg, inc)
            if added is not None:
                frame_events.append(added)

        # 1. Phone & Person Detection
        phone_count = sum(1 for d in yolo_detections if d['label'] == 'cell phone')
        person_count = sum(1 for d in yolo_detections if d['label'] == 'person')
        results["phone_detected"] = phone_count > 0
        if results["phone_detected"]:
            record_event("Phone usage detected", 40)

        # 2. Face Analytics
        num_faces = len(face_data)
        results["face_present"] = num_faces > 0
        results["multiple_people"] = num_faces > 1 or person_count > 1

        has_pose = bool(pose_data and pose_data.get("confidence_level") not in (None, "unknown"))

        if num_faces == 0:
            if self.absence_start is None:
                self.absence_start = current_time
            elif current_time - self.absence_start > 3.0: # 3s absence threshold
                record_event("User not present", 30)
        else:
            self.absence_start = None
            # Extract analytics from primary face
            face = face_data[0]
            results["eye_contact_pct"] = face["eye_contact_pct"]
            self.eye_contact_scores.append(face["eye_contact_pct"])
            
            # 3. Looking Down / Distracted Logic
            pose = face["pose"]["direction"]
            if pose == "down":
                if self.looking_down_start is None:
                    self.looking_down_start = current_time
                elif current_time - self.looking_down_start > 5.0:
                    if results["phone_detected"]:
                        record_event("High Confidence Cheating (Phone + Down)", 50)
                    else:
                        record_event("Looking Away / Distracted", 20)
            else:
                self.looking_down_start = None
                
            # 4. General Looking Away (Left/Right)
            if pose in ["left", "right"]:
                if self.gaze_away_start is None:
                    self.gaze_away_start = current_time
                elif current_time - self.gaze_away_start > 5.0:
                    record_event(f"Looking {pose} away", 15)
            else:
                self.gaze_away_start = None
            
            # 4.5 Face-based Confidence Fallback (when full body pose is not visible)
            if not has_pose:
                avg_eye = face["eye_contact_pct"]
                direction = face["pose"]["direction"]
                
                if avg_eye > 80 and direction == "center":
                    face_confidence = "confident"
                elif avg_eye < 40 or direction != "center":
                    face_confidence = "nervous"
                else:
                    face_confidence = "neutral"
                
                self.confidence_scores.append(face_confidence)
                results["behavior"]["confidence_level"] = face_confidence
                face_y = face["landmarks"][1].y # nose y
                if face_y < 0.4:
                    results["behavior"]["posture_score"] = 85
                else:
                    results["behavior"]["posture_score"] = 65
                
                self.posture_scores.append(results["behavior"]["posture_score"])

        # 5. Pose Analysis (Body Language & Confidence)
        if has_pose:
            self.total_frames_analyzed += 1
            results["behavior"]["confidence_level"] = pose_data.get("confidence_level", "unknown")
            results["behavior"]["posture_score"] = pose_data.get("posture_score", 0)
            results["behavior"]["fidgeting_rate"] = pose_data.get("fidgeting_detected", False)
            results["behavior"]["body_language_cues"] = pose_data.get("body_language_cues", [])
            results["behavior"]["leaning"] = pose_data.get("leaning", "unknown")
            
            if pose_data.get("confidence_level"):
                self.confidence_scores.append(pose_data["confidence_level"])
            if pose_data.get("posture_score"):
                self.posture_scores.append(pose_data["posture_score"])
            if pose_data.get("fidgeting_detected"):
                self.fidgeting_detected_frames += 1
            
            # Log behavior observations periodically
            if self.total_frames_analyzed == 1 or self.total_frames_analyzed % 5 == 0:
                observation = self._create_behavior_observation(pose_data)
                if observation:
                    self.behavior_observations.append({
                        "timestamp": time.strftime("%H:%M:%S"),
                        "observation": observation
                    })

        # 6. Multiple People Rule
        if results["multiple_people"]:
            record_event("Multiple people detected", 50)

        # Determine overall status
        if self.suspicion_score > 60:
            results["status"] = "Highly Suspicious"
        elif self.suspicion_score > 30:
            results["status"] = "Suspicious"
        
        results["alerts"] = [ev["message"] for ev in frame_events]
        results["new_events"] = frame_events
        results["suspicion_score"] = self.suspicion_score
        return results

    def _add_log(self, message, score_inc):
        """Adds a log and updates score with a 5s cooldown per message type."""
        now = time.time()
        if message not in self.last_log_time or now - self.last_log_time[message] > 5.0:
            entry = {
                "timestamp": time.strftime("%H:%M:%S"),
                "message": message,
                "score_increment": score_inc
            }
            self.logs.append(entry)
            self.suspicion_score = min(100, self.suspicion_score + score_inc)
            self.last_log_time[message] = now
            return entry
        return None

    def get_logs(self):
        return self.logs

    def _create_behavior_observation(self, pose_data):
        """Create a concise behavior observation from pose data."""
        observations = []
        
        confidence = pose_data.get("confidence_level", "unknown")
        if confidence == "confident":
            observations.append("appears confident and composed")
        elif confidence == "nervous":
            observations.append("showing signs of nervousness")
        
        posture = pose_data.get("posture_score", 0)
        if posture > 80:
            observations.append("excellent upright posture")
        elif posture < 60:
            observations.append("poor posture detected")
        
        if pose_data.get("fidgeting_detected"):
            observations.append("fidgeting/notable movement")
        
        leaning = pose_data.get("leaning", "center")
        if leaning == "forward":
            observations.append("leaning forward - engaged")
        elif leaning == "backward":
            observations.append("leaning back - possibly disengaged")
        
        if observations:
            return "; ".join(observations)
        return None

    def get_behavior_summary(self):
        """Generate a summary of behavioral observations for the report."""
        if not self.confidence_scores:
            return {
                "overall_confidence": "neutral",
                "avg_posture_score": 75.0,
                "fidgeting_rate": 0,
                "avg_eye_contact": 0,
                "behavior_observations": ["System active; biometric stream analyzing candidate composure."]
            }
        
        confident_count = self.confidence_scores.count("confident")
        nervous_count = self.confidence_scores.count("nervous")
        total = len(self.confidence_scores)
        
        if confident_count / total > 0.5:
            overall = "confident"
        elif nervous_count / total > 0.4:
            overall = "nervous"
        else:
            overall = "neutral"
        
        avg_posture = sum(self.posture_scores) / len(self.posture_scores) if self.posture_scores else 0
        fidget_rate = (self.fidgeting_detected_frames / self.total_frames_analyzed * 100) if self.total_frames_analyzed > 0 else 0
        
        # Calculate avg eye contact if we had face frames
        # We need to track eye contact scores similarly to posture
        avg_eye = 0
        if hasattr(self, 'eye_contact_scores') and self.eye_contact_scores:
            avg_eye = sum(self.eye_contact_scores) / len(self.eye_contact_scores)

        return {
            "overall_confidence": overall,
            "avg_posture_score": round(avg_posture, 1),
            "fidgeting_rate": round(fidget_rate, 1),
            "avg_eye_contact": round(avg_eye, 1),
            "behavior_observations": self.behavior_observations[-10:] if self.behavior_observations else []
        }

    def reset(self):
        self.suspicion_score = 0
        self.logs = []
        self.last_log_time = {}
        self.absence_start = None
        self.looking_down_start = None
        self.gaze_away_start = None
        self.behavior_observations = []
        self.confidence_scores = []
        self.posture_scores = []
        self.fidgeting_detected_frames = 0
        self.total_frames_analyzed = 0
        self.eye_contact_scores = []
        self.pose_state = {}
