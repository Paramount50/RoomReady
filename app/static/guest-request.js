"use strict";
const form = document.querySelector("#guest-request-form");
const message = document.querySelector("#guest-message");
const statusText = document.querySelector("#guest-status");
const sendButton = document.querySelector("#send-request");
const count = document.querySelector("#character-count");
let submissionId = crypto.randomUUID();
message.addEventListener("input", () => { count.textContent = message.value.length; });
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!message.value.trim() || message.value.length > 1500 || sendButton.disabled) return;
  sendButton.disabled = true;
  statusText.textContent = "Sending…";
  try {
    const response = await fetch("/api/guest-requests", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({room_number: Number(form.dataset.roomNumber), submission_id: submissionId, message: message.value})});
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || `Request failed (${response.status}).`);
    statusText.textContent = "Thanks. Your request was sent to the staff.";
    message.value = "";
    count.textContent = "0";
    submissionId = crypto.randomUUID();
  } catch (error) {
    statusText.textContent = `Could not send: ${error.message}. Your message is saved here; retry to send it.`;
  } finally {
    sendButton.disabled = false;
  }
});
