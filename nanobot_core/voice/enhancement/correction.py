import time
from typing import List, Dict, Optional
from dataclasses import dataclass, field
import numpy as np
import ollama

from .common import NBestResult, NBestHypothesis, CorrectionRequest, CorrectionResult

@dataclass
class NBestConfig:
    confidence_threshold: float = 0.7

class NBestProcessor:
    """Process N-best hypotheses from faster-whisper"""
    
    def __init__(self, config: NBestConfig = None):
        self.config = config or NBestConfig()
    
    def process(self, segments_or_hypotheses) -> NBestResult:
        """
        Process results. 
        Input can be list of strings (simple) or list of objects.
        """
        hypotheses = self._extract_hypotheses(segments_or_hypotheses)
        agreement = self._calculate_agreement(hypotheses)
        low_conf = self._identify_low_confidence(hypotheses)
        alternatives = self._extract_alternatives(hypotheses)
        best = self._select_best(hypotheses, agreement, low_conf)
        
        return NBestResult(
            best_hypothesis=best,
            all_hypotheses=hypotheses,
            agreement_score=agreement,
            low_confidence_segments=low_conf,
            alternative_word_options=alternatives,
        )
    
    def _extract_hypotheses(self, input_data) -> List[NBestHypothesis]:
        """
        Convert input to standard NBestHypothesis list.
        Supports list of strings or faster-whisper segments.
        """
        hyps = []
        if isinstance(input_data, list):
            for i, item in enumerate(input_data):
                if isinstance(item, str):
                    # Just a string
                    hyps.append(NBestHypothesis(
                        text=item,
                        confidence=1.0 if i == 0 else 0.8,
                        tokens=[],
                        log_probability=0.0
                    ))
                elif hasattr(item, 'text'): # Segment object
                    hyps.append(NBestHypothesis(
                        text=item.text,
                        confidence=np.exp(item.avg_logprob) if getattr(item, 'avg_logprob', None) else 0.8,
                        tokens=getattr(item, 'tokens', []),
                        log_probability=getattr(item, 'avg_logprob', 0.0),
                        word_timestamps=getattr(item, 'words', [])
                    ))
                elif isinstance(item, dict):
                    hyps.append(NBestHypothesis(
                        text=item.get('text', ''),
                        confidence=item.get('confidence', 0.8),
                        tokens=item.get('tokens', []),
                        log_probability=item.get('log_prob', 0.0),
                        word_timestamps=item.get('word_timestamps', [])
                    ))
        
        if not hyps:
            # Fallback
            hyps.append(NBestHypothesis("", 0.0, [], 0.0))
            
        return hyps

    def _calculate_agreement(self, hypotheses: List[NBestHypothesis]) -> float:
        if len(hypotheses) < 2:
            return 1.0
        
        # Simple Jaccard on tokens if available, else words
        sets = []
        for h in hypotheses:
            if h.tokens:
                sets.append(set(h.tokens))
            else:
                sets.append(set(h.text.split())) # fallback to words
        
        if not sets: return 1.0
        
        common = set.intersection(*sets)
        union = set.union(*sets)
        
        return len(common) / len(union) if union else 1.0

    def _identify_low_confidence(self, hypotheses: List[NBestHypothesis]) -> List[int]:
        low_conf = []
        for i, hyp in enumerate(hypotheses):
            if hyp.confidence < self.config.confidence_threshold:
                low_conf.append(i)
        return low_conf

    def _extract_alternatives(self, hypotheses: List[NBestHypothesis]) -> Dict[int, List[str]]:
        # Placeholder for complex alignment
        return {}

    def _select_best(self, hypotheses: List[NBestHypothesis], agreement, low_conf) -> NBestHypothesis:
        # Default to first (highest score usually)
        return hypotheses[0]

@dataclass
class LLMConfig:
    """Configuration for Ollama inference"""
    model_name: str = "qwen2.5:0.5b-instruct-q8_0"
    temperature: float = 0.2
    max_tokens: int = 512

class LLMInferenceEngine:
    """Ollama-based LLM inference engine"""
    
    def __init__(self, config: LLMConfig):
        self.config = config
    
    def generate(self, prompt: str, max_tokens: int = 512, temperature: float = 0.2) -> str:
        try:
            response = ollama.generate(
                model=self.config.model_name,
                prompt=prompt,
                options={
                    "num_predict": max_tokens or self.config.max_tokens,
                    "temperature": temperature or self.config.temperature,
                }
            )
            return response.get("response", "")
        except Exception as e:
            print(f"Ollama generation failed: {e}")
            return ""

class ASRErrorCorrector:
    """LLM-based error correction for ASR output"""
    
    def __init__(self, llm_engine: LLMInferenceEngine):
        self.llm = llm_engine
        
    def correct(self, request: CorrectionRequest) -> CorrectionResult:
        start_time = time.time()
        
        if not self._needs_correction(request):
            return CorrectionResult(
                corrected_text=request.raw_text,
                corrections_applied=[],
                confidence_improvement=0.0,
                processing_time_ms=(time.time() - start_time) * 1000,
            )
            
        prompt = self._build_correction_prompt(request)
        corrected = self.llm.generate(prompt, max_tokens=len(request.raw_text)*2)
        
        # Simple cleanup
        corrected = corrected.strip().replace('"', '')
        if "Corrected Transcription:" in corrected:
            corrected = corrected.split("Corrected Transcription:")[-1].strip()

        return CorrectionResult(
            corrected_text=corrected,
            corrections_applied=[], # Diff logic omitted for brevity
            confidence_improvement=0.1, # Dummy
            processing_time_ms=(time.time() - start_time) * 1000,
        )

    def _needs_correction(self, request: CorrectionRequest) -> bool:
        # Check if model is reachable
        if not self.llm.config.model_name:
            return False
        
        if not request.low_confidence_segments:
            return False
            
        snr = request.audio_features.get("snr", 50)
        if snr > 30:
            return False
            
        return True

    def _build_correction_prompt(self, request: CorrectionRequest) -> str:
        # Format context for the LLM
        context_str = ""
        if request.context:
            context_str = "\n".join([f"{c.get('role', 'user')}: {c.get('content', '')}" for c in request.context[-3:]])

        return f"""You are an expert audio transcript editor for a "College Buddy" AI. 
The user speaks a mix of English, Hindi, and Gujarati. 
Your task is to fix transcription errors, remove stutters (even if words are between them), and clean up filler words while keeping the casual "Buddy" vibe.

GUIDELINES:
1. Fix obvious phonetic errors (e.g., "what's a name" -> "what's your name").
2. Remove fillers: um, uh, like, accha, matlab, okay, saru, etc.
3. Remove repetitions even if not adjacent: "what's a name buddy can you tell me what's a name" -> "Buddy, can you tell me what's your name?"
4. Keep the code-switching (Hinglish/Gujlish) but make it readable.
5. If the transcript is obviously a hallucination (like Japanese/random characters), return an empty string.
6. DO NOT be formal. Keep it chill.

CONTEXT (Last few turns):
{context_str}

RAW TRANSCRIPT:
"{request.raw_text}"

CORRECTED TRANSCRIPT (Provide ONLY the text):"""
