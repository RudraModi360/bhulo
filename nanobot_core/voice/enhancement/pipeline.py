import logging
import numpy as np
from pathlib import Path

from .audio import AudioFeatureExtractor
from .text import DisfluencyDetector, DisfluencyConfig, LanguageDetector
from .correction import ASRErrorCorrector, LLMInferenceEngine, LLMConfig, NBestProcessor, CorrectionRequest
from .healing import SelfHealingEngine

logger = logging.getLogger(__name__)

class VoiceEnhancementPipeline:
    """
    Orchestrates the voice enhancement process.
    Designed for real-time use cases.
    """
    
    def __init__(self, workspace_path: Path):
        self.workspace_path = workspace_path
        
        # Audio
        self.audio_extractor = AudioFeatureExtractor()
        
        # Text
        self.disfluency = DisfluencyDetector(DisfluencyConfig(
            remove_fillers=True,
            remove_repetitions=True
        ))
        self.language_detector = LanguageDetector()
        
        # Correction (LLM)
        # Check if model exists, if not, careful
        # We'll use a default config but user can override
        llm_config = LLMConfig() 
        # Ideally check if model file exists at llm_config.model_path 
        # For now, if LLM fails to load, ASRErrorCorrector handles it gracefully.
        
        self.llm_engine = LLMInferenceEngine(llm_config)
        self.corrector = ASRErrorCorrector(self.llm_engine)
        self.nbest_processor = NBestProcessor()
        
        # Healing
        self.healing = SelfHealingEngine(str(workspace_path / "voice_healing.json"))
        
    def process(self, text: str, audio_chunk: np.ndarray, context: list = None) -> str:
        """
        Main entry point for enhancement.
        """
        # 1. Feature Extraction
        audio_features = self.audio_extractor.extract(audio_chunk)
        
        # Check for sound being too low. 
        # Lowered threshold to 0.0003 to be less aggressive.
        # Only flag as low volume if there's actually some sound (> 0.00005)
        if 0.00005 < audio_features.energy < 0.0003:
            logger.debug(f"Audio volume low: {audio_features.energy}")
            if text and text.strip():
                # Allow processing but signal low volume
                processed = self._run_pipeline(text, audio_features, context)
                return "[LOW_VOLUME]" + processed
            return "[LOW_VOLUME]"

        if not text or not text.strip():
            return text
            
        return self._run_pipeline(text, audio_features, context)

    def _run_pipeline(self, text: str, audio_features, context: list = None) -> str:
        """Internal pipeline runner"""
        # 2. Disfluency Removal (Fast & Deterministic)
        fillers = self.disfluency.detect_fillers(text, audio_features.duration_ms)
        repetitions = self.disfluency.detect_repetitions(text)
        cleaned_text = self.disfluency.remove_disfluencies(text, fillers, repetitions)
        
        # 4. Error Correction (LLM-based)
        should_correct = False
        if audio_features.snr < 30.0:
            should_correct = True
        elif len(cleaned_text.split()) > 2:
            should_correct = True
            
        if should_correct:
             req = CorrectionRequest(
                 raw_text=cleaned_text,
                 n_best_hypotheses=[cleaned_text],
                 context=context or [],
                 audio_features={"snr": audio_features.snr},
                 low_confidence_segments=[0]
             )
             res = self.corrector.correct(req)
             
             if not res.corrected_text.strip() and cleaned_text.strip():
                 return ""
                 
             cleaned_text = res.corrected_text
             
        # 5. Self Healing
        cleaned_text = self.healing.apply_healing(cleaned_text)
        
        return cleaned_text
