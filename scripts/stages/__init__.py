from stages.draft import DraftStage
from stages.edit import EditStage
from stages.verify import VerifyStage
from stages.literary import LiteraryStage
from stages.proofread import ProofreadStage

STAGE_LLM_CONFIG = {
    "draft": DraftStage(),
    "edit": EditStage(),
    "verify": VerifyStage(),
    "literary": LiteraryStage(),
    "proofread": ProofreadStage(),
}
