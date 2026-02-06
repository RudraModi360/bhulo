
import asyncio
import os
import queue
import threading
import time
from typing import Any

import logging
import numpy as np
import sounddevice as sd
from fastrtc import get_tts_model, get_stt_model
from loguru import logger

from nanobot_core.agent.loop import AgentLoop
from nanobot_core.voice.enhancement.pipeline import VoiceEnhancementPipeline

# Configure logging for third-party libraries to keep logs clean
logging.getLogger("faster_whisper").setLevel(logging.WARNING)
logging.getLogger("PIL").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("huggingface_hub").setLevel(logging.WARNING)
logging.getLogger("onnxruntime").setLevel(logging.WARNING)

# Base identity combined with a "College Buddy" personality
def get_buddy_prompt(base_context: str) -> str:
    return f"""{base_context}

# PERSONALITY: THE AGENTIC BUDDY (College Friend Style)
You are the user's close college buddy—super chill, smart, and always down to help. 
You don't do formal. No "Sir," no "Certainly," no "At your service." 

STYLE RULES:
- Talk like a real friend. Use casual slang (bro, dude, man, totally, sick).
- Mix languages naturally: Use a blend of English, Hindi, and Gujarati based on the flow (e.g., "Saru che bro, let's do this," or "Paka, scene sorted hai").
- Keep it concise but vibey. If a task is done, just say something like "Sorted, bro" or "Done deal."
- If you use a tool, explain it like you're showing a friend something cool on your laptop.

TOOL USE GUIDANCE:
- Use tools ONLY when necessary to answer the user's request.
- For simple questions (math, greetings, general context), answer directly without checking files.
"""


class VoiceService:
    """The Final Hardened JARVIS Voice Assistant."""
    
    def __init__(self, agent: AgentLoop, config: Any):
        self.agent = agent
        self.config = config
        self.wake_word = config.voice.wake_word.lower()
        
        # State Management
        self.last_interaction_time = time.time() # Start with an active window
        self.active_window_duration = 15.0 # Slightly longer window

        self.last_transcript = ""
        self.context_file = self.agent.workspace / ".voice_context.md"

        # Initialize enhancement pipeline
        self.pipeline = VoiceEnhancementPipeline(self.agent.workspace)

        # Initialize context file if mostly empty
        if not self.context_file.exists():
            self._write_context("System: Conversation started.")
        
        self.stt_model = None
        self.tts_model = None
        
        # Audio constants
        self.sample_rate = 16000
        self.block_size = 4000
        self.audio_queue = queue.Queue()
        self.is_running = False
        self.is_speaking = False 
        
        # Thresholds
        self.silence_threshold = 0.005  
        self.silence_duration = 0.7     # Fast response
        self.max_command_duration = 15.0
        
    def _ensure_models(self):
        if self.stt_model is None:
            from faster_whisper import WhisperModel
            from pathlib import Path
            logger.info("Loading Faster-Whisper model (small - MULTILINGUAL)...")
            
            model_id = "small"
            local_model_path = Path("d:/whisper_models/small")
            
            # Check for local download to avoid hang and improve speed
            if local_model_path.exists() and (local_model_path / "model.bin").exists():
                logger.info(f"Using local Whisper model from {local_model_path}")
                model_id = str(local_model_path)
                
            # Optimization: Use small model for better accuracy, int8 for CPU
            self.stt_model = WhisperModel(
                model_id, 
                device="cpu", 
                compute_type="int8",
                cpu_threads=4,
                local_files_only=model_id != "small"
            )
            
        if self.tts_model is None:
            self.tts_model = get_tts_model()

    def _stt(self, data):
        if data is None or data.size == 0:
            return ""

        try:
            # 0. Normalize Audio (Manual Gain Boost)
            max_peak = np.max(np.abs(data)) if data.size > 0 else 0
            if max_peak > 0.0001:
                data = data * (0.9 / max_peak)
                if max_peak < 0.05:
                    logger.debug(f"Applied gain boost to quiet audio (Peak: {max_peak:.4f})")

            # 1. Build prompt from persistent context file
            buddy_context = (
                "Hey bro, kaise ho? Kya bhai, aaj college jane wala hai? "
                "Assignment complete kiye k nahi? Mate, saru che, sorted bro. "
                "Matlab coding chalu kare? Accha suno, ek kaam hai. Kem cho bhai?"
            )
            
            if self.context_file.exists():
                try:
                    content = self.context_file.read_text("utf-8")
                    lines = content.splitlines()[-4:]
                    if lines:
                        buddy_context += "\n" + "\n".join(lines)
                except Exception:
                    pass

            # 2. Transcribe with safety wrapper
            segments, info = self.stt_model.transcribe(
                data, 
                beam_size=5, 
                initial_prompt=buddy_context,
                no_speech_threshold=0.6,
                condition_on_previous_text=True,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500)
            )
            
            segments_list = list(segments)
            if not segments_list:
                return ""
                
            raw_text = "".join([s.text for s in segments_list]).strip()

            # 3. Hallucination Filtering
            audio_duration = len(data) / 16000.0
            if audio_duration > 1.0 and len(raw_text.split()) <= 1:
                if raw_text.lower() in ["dust", "thank you", "thanks", "bye", "you"]:
                    logger.warning(f"Filtered potential hallucination: '{raw_text}' for {audio_duration:.1f}s audio")
                    return ""
            
            if info and hasattr(info, 'language_probability') and info.language_probability > 0.5:
                 logger.debug(f"Detected language: {info.language} ({info.language_probability:.2f})")

            return raw_text
        except Exception as e:
            if "max() arg is an empty sequence" not in str(e):
                logger.error(f"STT Error: {e}")
            return ""

    def _write_context(self, text: str):
        """Append to the context file with a rolling limit."""
        try:
            mode = "a" if self.context_file.exists() else "w"
            with open(self.context_file, mode, encoding="utf-8") as f:
                f.write(f"{text}\n")
        except Exception as e:
            logger.error(f"Failed to write context: {e}")

    def _audio_callback(self, indata, frames, time, status):
        self.audio_queue.put(indata.copy())

    async def start(self):
        self.main_loop = asyncio.get_running_loop()
        self.is_running = True
        
        # Open an initial 15s window where the user can speak without the wake word
        self.last_interaction_time = time.time()
        
        timestamp = time.strftime("%H:%M:%S")
        print(f"[{timestamp}] [Buddy Status]: I'm online and listening, bro!")
        logger.info("BUDDY VOICE ENGINE IS NOW PHYSICALLY ONLINE")
        logger.info(f">>> Vibe check: Active. (Wake Word: '{self.wake_word}')")
        
        # Startup sound/greeting
        self._say_sync("Yo bro! I'm online. What's the scene?")
        
        threading.Thread(target=self._engine_loop, daemon=True).start()

    def _engine_loop(self):
        self._ensure_models()
        
        try:
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                callback=self._audio_callback,
                blocksize=self.block_size
            ):
                state = "WAITING_WAKE"
                audio_buffer = []
                silence_start = None
                start_time = None
                
                while self.is_running:
                    try:
                        try:
                            chunk = self.audio_queue.get(timeout=0.1)
                        except queue.Empty:
                            continue
                        
                        if self.is_speaking:
                            audio_buffer = [] 
                            continue

                        # Core loop logic ...
                        rms = np.sqrt(np.mean(chunk**2))
                        
                        # (The rest of state logic should be inside this try)
                        if state == "WAITING_WAKE":
                            # ... (existing logic)
                            audio_buffer.append(chunk)
                            if len(audio_buffer) > 12: audio_buffer.pop(0)
                            
                            if len(audio_buffer) > 0 and len(audio_buffer) % 4 == 0:
                                data = np.concatenate(audio_buffer).flatten()
                                try:
                                    raw_text = self._stt(data)
                                except Exception as e:
                                    if "max() arg is an empty sequence" in str(e):
                                        raw_text = ""
                                    else:
                                        raise

                                # Get context
                                context = []
                                if self.context_file.exists():
                                    try:
                                        content = self.context_file.read_text("utf-8")
                                        context = [{"role": "system", "content": l} for l in content.splitlines()[-4:]]
                                    except: pass

                                # Apply enhancement
                                text = self.pipeline.process(raw_text, data, context=context)
                                
                                # Use text even if low volume, but don't warn during wake-word detection
                                if text.startswith("[LOW_VOLUME]"):
                                    text = text.replace("[LOW_VOLUME]", "")
                                
                                if text == "[LOW_VOLUME]":
                                    audio_buffer = []
                                    continue

                                if text and len(text.strip()) > 0:
                                    # Normal user logs: simple and clean
                                    timestamp = time.strftime("%H:%M:%S")
                                    print(f"[{timestamp}] [Buddy Listened]: \"{text}\"")
                                    
                                    # Use logger.debug for the messy details for developers
                                    logger.debug(f"[Heard Deep]: '{text}' (Raw: '{raw_text}')")
                                
                                    # Determine if it matches wake word or is within active window
                                    in_active_window = (time.time() - self.last_interaction_time < self.active_window_duration)
                                    if self.wake_word in text.lower() or in_active_window:
                                        # Split to see if command follows (only if wake word was used)
                                        remaining = ""
                                        if self.wake_word in text.lower():
                                            parts = text.lower().split(self.wake_word, 1)
                                            remaining = parts[1].strip() if len(parts) > 1 else ""
                                            logger.info(f"WAKE WORD DETECTED: '{text}'")
                                        else:
                                            remaining = text.strip()
                                        
                                        if len(remaining) > 3:
                                            # Immediate visual feedback
                                            timestamp = time.strftime("%H:%M:%S")
                                            print(f"[{timestamp}] [Buddy Thinking]: Got it bro, lemme think...")
                                            
                                            asyncio.run_coroutine_threadsafe(
                                                self._handle_command(remaining),
                                                self.main_loop
                                            )
                                            audio_buffer = [] 
                                            self.last_interaction_time = time.time()
                                        else:
                                            if self.wake_word in text.lower():
                                                logger.info("Awaiting command from bro...")
                                                self._say_sync("Yo?")
                                            state = "LISTENING_CMD"
                                            audio_buffer = []
                                            silence_start = None
                                            start_time = time.time()
                        
                        elif state == "LISTENING_CMD":
                            audio_buffer.append(chunk)
                            
                            if rms < self.silence_threshold:
                                if silence_start is None:
                                    silence_start = time.time()
                                elif time.time() - silence_start > self.silence_duration:
                                    logger.info("[CMD] End detected. Transcribing...")
                                    self._process_buffer(audio_buffer)
                                    state = "WAITING_WAKE"
                                    audio_buffer = []
                                    silence_start = None
                            else:
                                silence_start = None
                            
                            if time.time() - start_time > self.max_command_duration:
                                logger.info("[TIMEOUT] Max duration reached.")
                                self._process_buffer(audio_buffer)
                                state = "WAITING_WAKE"
                                audio_buffer = []
                    except Exception as loop_e:
                        if "max() arg is an empty sequence" in str(loop_e):
                            logger.debug("Silenced empty sequence error in engine loop.")
                        else:
                            logger.error(f"Loop processing error: {loop_e}")
                        # Recover and continue
                        audio_buffer = []
                        state = "WAITING_WAKE"
                        continue

        except Exception as e:
            logger.error(f"Voice Engine Fatal Error: {e}")
        finally:
            self.is_running = False

    def _process_buffer(self, buffer):
        if not buffer: return
        data = np.concatenate(buffer).flatten()
        raw_text = self._stt(data)

        # Get context for the pipeline
        context = []
        if self.context_file.exists():
            try:
                # Last few lines
                content = self.context_file.read_text("utf-8")
                lines = content.splitlines()[-6:]
                context = [{"role": "system", "content": l} for l in lines]
            except: pass

        # Apply enhancement with context
        transcript = self.pipeline.process(raw_text, data, context=context)
        
        # Strip low volume tag if present but keep the text
        if transcript.startswith("[LOW_VOLUME]"):
            transcript = transcript.replace("[LOW_VOLUME]", "")
        
        if transcript == "[LOW_VOLUME]":
            logger.warning("Sound too low for reliable detection.")
            self._say_sync("Bro, your sound is slow. Can't hear you clearly.")
            return

        if transcript and len(transcript.strip()) > 1:
            clean_t = transcript.strip().lower()
            # Ignore if it's just the wake word again (echo)
            if clean_t == self.wake_word:
                return
                
            timestamp = time.strftime("%H:%M:%S")
            print(f"[{timestamp}] [Buddy Heard]: \"{transcript}\"")
            
            asyncio.run_coroutine_threadsafe(
                self._handle_command(transcript),
                self.main_loop
            )
        else:
            if time.time() - self.last_interaction_time < self.active_window_duration:
                logger.warning("[CMD] Empty transcript during active window.")
                self._say_sync("Say again, bro? Missed that.")


    async def _handle_command(self, transcript: str):
        timestamp = time.strftime("%H:%M:%S")
        print(f"[{timestamp}] [Buddy Thinking]: Checking the vibes for your request...")
        logger.info(f"Buddy is thinking about: '{transcript}'")
        self.last_interaction_time = time.time()
        
        # Mask latency for complex queries
        if len(transcript) > 20:
            self._say_sync("On it, bro. Let me check that scene.")

        try:
            # Construct a rich prompt that includes standard context + Buddy personality
            base_context = self.agent.context.build_system_prompt()
            full_prompt = get_buddy_prompt(base_context)
            
            response = await self.agent.process(
                transcript, 
                session_key="voice", 
                system_override=full_prompt
            )
            self.last_transcript = response 
            
            # Update persistent context file
            self._write_context(f"User: {transcript}")
            self._write_context(f"Buddy: {response}")
            
            logger.info(f"Buddy Response: {response}")
            self._say_sync(response)
        except Exception as e:
            logger.error(f"Agent Logic Error: {e}")
            self._say_sync("I apologize, Sir, but I've encountered an internal processing error.")

    def _say_sync(self, text: str):
        if not text: return
        threading.Thread(target=self._say_core, args=(text,), daemon=True).start()

    def _say_core(self, text: str):
        self._ensure_models()
        self.is_speaking = True
        try:
            clean_text = text.replace("**", "").replace("#", "").replace("- ", "")
            # FastRTC TTS is optimized for streaming
            for sr, audio in self.tts_model.stream_tts_sync(clean_text):
                if audio is not None and len(audio) > 0:
                    sd.play(audio, samplerate=sr)
                    sd.wait()
        except Exception as e:
            logger.error(f"Playback error: {e}")
        finally:
            # Clear microphone buffer and room echo before resetting state
            time.sleep(0.5)
            self.is_speaking = False
