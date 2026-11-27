import type { CoachSettings, Message } from "./types";
import { escape } from "./ui";

export interface Adjustment {
  messageId: string;
  mode: "edit" | "redo" | "regenerate";
  text: string;
  settings: CoachSettings;
  requestId: string;
  historyVersion: number;
}

export function messageTools(message: Message, disabled: string): string {
  if (message.role === "user") {
    return `<div class="message-tools"><button class="text-button" data-action="adjust" data-mode="edit" data-id="${message.id}" ${disabled}>Edit response</button><button class="text-button" data-action="adjust" data-mode="redo" data-id="${message.id}" ${disabled}>Redo from here</button></div>`;
  }
  return `<div class="message-tools"><button class="text-button" data-action="adjust" data-mode="regenerate" data-id="${message.id}" ${disabled}>Adjust coach response</button></div>`;
}

export function adjustmentDialog(
  adjustment: Adjustment, busy: string, error: string, responseLimit = 1500,
): string {
  const { mode, settings } = adjustment;
  const labels = {
    edit: ["Find a different way to say it.", "Replace your response", "Save & check"],
    redo: ["Another try, from here.", "Redo this response", "Remove & redo"],
    regenerate: ["A coach that meets you here.", "Adjust this response", "Apply & regenerate"],
  }[mode];
  return `<dialog id="modal" aria-labelledby="modal-title" class="adjustment-dialog">
    <button class="icon-button modal-close" data-action="close-modal" aria-label="Close conversation adjustment" ${busy ? "disabled" : ""}>×</button>
    <div class="eyebrow">RESHAPE THE CONVERSATION</div><h2 id="modal-title">${labels[0]}</h2>
    <p class="rewrite-warning">${mode === "regenerate" ? "This coach response and everything after it will be replaced." : "This response and everything after it will be removed."} Later feedback and progress will be recalculated. This cannot be undone.</p>
    <form id="adjustment-form">
      ${mode === "edit" ? `<label class="field-label" for="replacement-text">${labels[1]}</label><textarea class="outlined-input" id="replacement-text" name="text" lang="fr" maxlength="${responseLimit}" rows="3" required>${escape(adjustment.text)}</textarea>` : ""}
      ${mode === "regenerate" ? `<label class="field-label" for="difficulty">Conversation difficulty</label>
        <select class="outlined-input" id="difficulty" name="difficulty"><option value="easier" ${settings.difficulty === "easier" ? "selected" : ""}>Easier · simpler words and more support</option><option value="lesson" ${settings.difficulty === "lesson" ? "selected" : ""}>Original lesson level</option><option value="harder" ${settings.difficulty === "harder" ? "selected" : ""}>Harder · a little more challenge</option></select>
        <label class="field-label" for="coach-guidance">Guide your coach <span>(optional)</span></label>
        <textarea class="outlined-input" id="coach-guidance" name="guidance" maxlength="500" rows="3" placeholder="For example: ask about food, use shorter questions, or help me practice the past tense.">${escape(settings.guidance)}</textarea>
        <p class="muted">These preferences apply to this response and future turns. Listening speed is separate.</p>` : ""}
      ${mode === "redo" ? '<p>You can record or type a fresh response to the same coach prompt.</p>' : ""}
      <button class="primary modal-start" type="submit" ${busy ? "disabled" : ""}>${busy ? escape(busy) : labels[2]}</button>
      ${error ? `<p class="modal-error" role="alert">${escape(error)}</p>` : ""}
    </form>
  </dialog>`;
}
