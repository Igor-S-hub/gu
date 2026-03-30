from stages.draft import config as draft
from stages.edit import config as edit
from stages.verify import config as verify
from stages.literary import config as literary
from stages.proofread import config as proofread

STAGE_LLM_CONFIG = {
    "draft": draft,
    "edit": edit,
    "verify": verify,
    "literary": literary,
    "proofread": proofread,
}
