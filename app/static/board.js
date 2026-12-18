"use strict";

const groups = [
  { status: "dirty", label: "Dirty", empty: "No rooms need cleaning right now." },
  { status: "occupied", label: "Occupied", empty: "No rooms are currently occupied." },
  { status: "ready", label: "Ready", empty: "No rooms are ready for the next guest yet." },
];

const roomGroups = document.querySelector("#room-groups");
const boardStatus = document.querySelector("#board-status");
const boardMessage = document.querySelector("#board-message");
const retryButton = document.querySelector("#retry-button");
const refreshButton = document.querySelector("#refresh-button");
const roomDialog = document.querySelector("#room-dialog");
const roomDetails = document.querySelector("#room-details");
const notificationPanel = document.querySelector("#ai-notification-panel");
const notificationStatus = document.querySelector("#ai-notification-status");
const notificationToggle = document.querySelector("#ai-notification-toggle");
const notificationContent = document.querySelector("#ai-notification-content");
const notificationList = document.querySelector("#ai-notification-list");
const notificationRetry = document.querySelector("#ai-notification-retry");
const reviewStatus = document.querySelector("#review-status");
const reviewList = document.querySelector("#review-list");
const reviewRetry = document.querySelector("#review-retry");

let rooms = [];
let selectedRoomNumber = null;
let hasLoaded = false;
let saving = false;
let loadingNotifications = false;
let acknowledgingNotification = false;
let notificationsExpanded = false;

function setBoardMessage(message, isError = false, canRetry = false) {
  boardMessage.textContent = message;
  boardStatus.classList.toggle("error", isError);
  retryButton.hidden = !canRetry;
}

function roomSubtitle(room) {
  if (room.current_open_turnover_task?.assigned_cleaner) {
    return `Cleaner: ${room.current_open_turnover_task.assigned_cleaner}`;
  }
  if (room.current_open_turnover_task) return "Cleaner needed";
  if (room.status === "dirty") return "Cleaning in progress";
  if (room.status === "occupied") return "Guest in room";
  const arrivalDate = room.arrival_priority?.arrival_date;
  return arrivalDate ? `Guest arriving ${formatArrivalDate(arrivalDate)}` : "";
}

function formatArrivalDate(value, includeYear = false) {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    ...(includeYear ? { year: "numeric" } : {}),
  }).format(new Date(year, month - 1, day));
}

function renderBoard() {
  roomGroups.replaceChildren();
  for (const group of groups) {
    const matchingRooms = rooms.filter((room) => room.status === group.status);
    const section = document.createElement("section");
    section.className = "room-group";

    const heading = document.createElement("div");
    heading.className = "group-heading";
    heading.innerHTML = `
      <h2 class="group-title"><span class="status-dot ${group.status}" aria-hidden="true"></span>${group.label}</h2>
      <span class="group-count" aria-label="${matchingRooms.length} rooms">${matchingRooms.length}</span>`;
    section.append(heading);

    if (matchingRooms.length === 0) {
      const empty = document.createElement("p");
      empty.className = "empty-group";
      empty.textContent = group.empty;
      section.append(empty);
    } else {
      const list = document.createElement("div");
      list.className = "room-list";
      for (const room of matchingRooms) {
        const row = document.createElement("button");
        row.className = "room-row";
        row.type = "button";
        row.dataset.roomNumber = room.room_number;
        row.setAttribute("aria-haspopup", "dialog");
        const priority = room.arrival_priority?.is_today
          ? '<span class="arrival-tag">Arrives today</span>'
          : "";
        const subtitle = roomSubtitle(room);
        row.innerHTML = `
          <span><span class="room-number">Room ${room.room_number}</span>
          ${subtitle ? `<span class="room-subtitle">${escapeHtml(subtitle)}</span>` : ""}</span>
          <span class="row-meta">${priority}<span class="row-chevron" aria-hidden="true">›</span></span>`;
        row.addEventListener("click", () => openRoom(room.room_number));
        list.append(row);
      }
      section.append(list);
    }
    roomGroups.append(section);
  }
  roomGroups.hidden = false;
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

async function loadRooms() {
  setBoardMessage("Loading rooms…");
  try {
    const response = await fetch("/api/rooms");
    if (!response.ok) throw new Error(await responseError(response));
    rooms = await response.json();
    hasLoaded = true;
    renderBoard();
    setBoardMessage(`${rooms.length} rooms loaded.`);

    if (selectedRoomNumber !== null && roomDialog.open) {
      const selectedRoom = rooms.find((room) => room.room_number === selectedRoomNumber);
      if (selectedRoom) renderRoomDetails(selectedRoom);
    }
  } catch (error) {
    setBoardMessage(`Could not load rooms: ${error.message}`, true, true);
    if (!hasLoaded) roomGroups.hidden = true;
  }
}

async function loadAiNotifications() {
  if (loadingNotifications || acknowledgingNotification) return;
  loadingNotifications = true;
  notificationRetry.hidden = true;
  try {
    const response = await fetch("/api/guest-requests/notifications");
    if (!response.ok) throw new Error(await responseError(response));
    const notifications = await response.json();
    notificationPanel.hidden = notifications.length === 0;
    notificationPanel.classList.remove("has-error");
    notificationStatus.classList.remove("error");
    notificationStatus.textContent = notifications.length
      ? `${notifications.length} new guest update${notifications.length === 1 ? "" : "s"}`
      : "";
    if (notifications.length === 0) notificationsExpanded = false;
    notificationToggle.hidden = notifications.length === 0;
    notificationToggle.textContent = notificationsExpanded ? "Hide" : "View";
    notificationToggle.setAttribute("aria-expanded", String(notificationsExpanded));
    notificationContent.hidden = !notificationsExpanded;
    notificationList.innerHTML = notifications.map((item) => {
      const classification = item.classification || {};
      const work = [
        ...(classification.tasks || []).map((task) => `Task: ${escapeHtml(task)}`),
        ...(classification.notes || []).map((note) => `Note: ${escapeHtml(note)}`),
      ];
      return `<article class="notification-card" data-notification-id="${item.id}">
        <div class="notification-card-heading"><strong>Room ${item.room_number}</strong><span>New AI update</span></div>
        <p class="notification-request">Guest: “${escapeHtml(item.request_text)}”</p>
        <ul class="notification-items">${work.map((entry) => `<li>${entry}</li>`).join("")}</ul>
        <button class="notification-seen" data-notification-seen type="button">Mark seen</button>
        <p class="notification-card-status" role="status" aria-live="polite"></p>
      </article>`;
    }).join("");
    notificationList.querySelectorAll("[data-notification-seen]").forEach((button) => {
      button.addEventListener("click", () => markAiNotificationSeen(button));
    });
  } catch (error) {
    notificationPanel.hidden = false;
    notificationPanel.classList.add("has-error");
    notificationStatus.textContent = "Could not check guest updates.";
    notificationStatus.classList.add("error");
    notificationToggle.hidden = true;
    notificationContent.hidden = true;
    notificationRetry.hidden = false;
  } finally {
    loadingNotifications = false;
  }
}

async function markAiNotificationSeen(button) {
  if (acknowledgingNotification) return;
  acknowledgingNotification = true;
  const card = button.closest(".notification-card");
  const status = card.querySelector(".notification-card-status");
  button.disabled = true;
  button.textContent = "Saving…";
  try {
    const response = await fetch(`/api/guest-requests/${card.dataset.notificationId}/seen`, {
      method: "POST",
    });
    if (!response.ok) throw new Error(await responseError(response));
    acknowledgingNotification = false;
    await Promise.all([loadAiNotifications(), loadRooms()]);
  } catch (error) {
    button.disabled = false;
    button.textContent = "Mark seen";
    status.textContent = `Could not mark seen: ${error.message}`;
    acknowledgingNotification = false;
  }
}

async function loadReviewRequests() {
  reviewStatus.textContent = "Loading requests…";
  reviewRetry.hidden = true;
  try {
    const response = await fetch("/api/guest-requests/review");
    if (!response.ok) throw new Error(await responseError(response));
    const requests = await response.json();
    reviewStatus.textContent = requests.length
      ? `${requests.length} request${requests.length === 1 ? "" : "s"} need review.`
      : "No requests need review.";
    reviewList.innerHTML = requests.map((request) => {
      const checkoutSuggested = request.classification?.checkout_requested;
      const actions = checkoutSuggested
        ? `<p class="review-suggestion">AI identified a checkout request. Confirm the guest has checked out before accepting.</p>
          <div class="review-actions" aria-label="Choose how to handle this request">
            <button class="review-action" data-review-action="checkout" type="button">Check out &amp; start cleaning</button>
            <button class="review-action quiet" data-review-action="close" type="button">Close</button>
          </div>`
        : `<div class="review-actions" aria-label="Choose how to handle this request">
            <button class="review-action" data-review-action="task" type="button">Make task</button>
            <button class="review-action" data-review-action="note" type="button">Save as note</button>
            <button class="review-action" data-review-action="both" type="button">Both</button>
            <button class="review-action quiet" data-review-action="close" type="button">Close</button>
          </div>`;
      return `<article class="review-card" data-review-id="${request.id}">
        <div class="review-message-heading"><strong>Room ${request.room_number}</strong><span>Request #${request.id}</span></div>
        <p class="review-message">${escapeHtml(request.request_text)}</p>
        ${actions}
        <p class="review-card-status" role="status" aria-live="polite"></p>
      </article>`;
    }).join("");
    reviewList.querySelectorAll("[data-review-action]").forEach((button) => {
      button.addEventListener("click", () => resolveReviewRequest(button));
    });
  } catch (error) {
    reviewStatus.textContent = `Could not load requests: ${error.message}`;
    reviewRetry.hidden = false;
  }
}

let resolvingReview = false;

async function resolveReviewRequest(button) {
  if (resolvingReview) return;
  resolvingReview = true;
  const card = button.closest(".review-card");
  const requestId = card.dataset.reviewId;
  const originalText = card.querySelector(".review-message").textContent;
  const action = button.dataset.reviewAction;
  const status = card.querySelector(".review-card-status");
  reviewList.querySelectorAll("button").forEach((item) => { item.disabled = true; });
  status.textContent = "Saving…";
  status.classList.remove("error");
  try {
    const response = await fetch(`/api/guest-requests/${requestId}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        action,
        tasks: action === "task" || action === "both" ? [originalText] : [],
        notes: action === "note" || action === "both" ? [originalText] : [],
      }),
    });
    if (!response.ok) throw new Error(await responseError(response));
    await Promise.all([loadReviewRequests(), loadRooms()]);
  } catch (error) {
    status.textContent = `Could not save: ${error.message}`;
    status.classList.add("error");
    reviewList.querySelectorAll("button").forEach((item) => { item.disabled = false; });
  } finally {
    resolvingReview = false;
  }
}

async function responseError(response) {
  try {
    const body = await response.json();
    return body.detail || `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

function openRoom(roomNumber) {
  selectedRoomNumber = roomNumber;
  const room = rooms.find((item) => item.room_number === roomNumber);
  if (room) renderRoomDetails(room);
  roomDialog.showModal();
}

function renderList(items, getText, emptyText) {
  if (!items.length) return `<p>${emptyText}</p>`;
  return `<ul class="detail-list">${items.map((item) => `<li>${escapeHtml(getText(item))}</li>`).join("")}</ul>`;
}

function renderRoomDetails(room) {
  const task = room.current_open_turnover_task;
  const arrivalDate = room.arrival_priority?.arrival_date;
  let actionMarkup = "<p class=\"action-copy\">No room action is available right now.</p>";

  if (room.status === "occupied") {
    actionMarkup = `
      <p class="action-copy">Checking out marks the room Dirty and starts cleaning.</p>
      <button class="primary-button" data-action="checkout" type="button">Check out room</button>`;
  } else if (room.status === "dirty" && task) {
    actionMarkup = `
      <p class="action-copy">${task.assigned_cleaner ? `Cleaner: ${escapeHtml(task.assigned_cleaner)}. Change the name to reassign.` : "Choose a cleaner for this room."}</p>
      <form id="cleaner-form" class="action-form">
        <input id="cleaner-name" name="cleaner_name" maxlength="120" placeholder="Cleaner name" aria-label="Cleaner name" value="${escapeHtml(task.assigned_cleaner || "")}" required>
        <button class="primary-button" data-action="assign" type="submit">${task.assigned_cleaner ? "Update cleaner" : "Assign cleaner"}</button>
      </form>
      <button class="secondary-action" data-action="complete" type="button">Mark room cleaned</button>`;
  } else if (room.status === "dirty") {
    actionMarkup = "<p class=\"action-copy\">No cleaning task is listed. Ask a supervisor to check.</p>";
  } else if (room.status === "ready") {
    actionMarkup = `
      <p class="action-copy">This room is ready for a guest.</p>
      <button class="primary-button" data-action="checkin" type="button">Check in guest</button>`;
  } else {
    actionMarkup = "<p class=\"action-copy\">No room action is available right now.</p>";
  }

  roomDetails.innerHTML = `
    <div class="dialog-content">
      <div class="dialog-topline">
        <div><p class="dialog-label">Room details</p><h2 class="dialog-title" id="dialog-title">Room ${room.room_number}</h2></div>
        <button class="close-button" type="button" aria-label="Close room details">×</button>
      </div>
      <span class="detail-status ${room.status}"><span class="status-dot ${room.status}" aria-hidden="true"></span>${room.status}</span>
      ${room.status === "dirty" ? `<section class="detail-section">
        <h3>Cleaning</h3>
        ${task ? `<p>${task.assigned_cleaner ? `Cleaner: ${escapeHtml(task.assigned_cleaner)}` : "No cleaner assigned yet."}</p>` : `<p>No cleaning task is listed.</p>`}
      </section>` : ""}
      ${room.status === "occupied" ? `<section class="detail-section">
        <div class="guest-request-heading"><h3>Guest requests</h3><a class="guest-form-link" href="/guest/${room.room_number}">Open guest form</a></div>
        ${renderGuestTasks(room.open_guest_tasks || [])}
      </section>` : ""}
      <section class="detail-section">
        <h3>Notes</h3>
        ${renderList(room.notes || [], (item) => item.note, "No notes.")}
        <form id="note-form" class="action-form detail-form">
          <input id="room-note" name="note" maxlength="500" placeholder="Add a note" aria-label="Add a note" required>
          <button class="secondary-action" data-action="note" type="submit">Save note</button>
        </form>
      </section>
      ${room.status !== "occupied" ? `<section class="detail-section">
        <h3>Next guest</h3>
        <p>${arrivalDate ? `Guest arriving ${escapeHtml(formatArrivalDate(arrivalDate, true))}${room.arrival_priority?.is_today ? " · Arrives today" : ""}` : "No guest arrival scheduled."}</p>
        <form id="arrival-form" class="action-form detail-form">
          <label class="arrival-field ${arrivalDate ? "has-date" : ""}">
            <input id="arrival-date" name="arrival_date" type="date" aria-label="Arrival date" value="${arrivalDate || ""}">
            <span aria-hidden="true">${arrivalDate ? escapeHtml(formatArrivalDate(arrivalDate, true)) : "Select arrival date"}</span>
          </label>
          <button class="secondary-action" data-action="arrival" type="submit">Save date</button>
        </form>
        <button class="clear-arrival" data-action="clear-arrival" type="button">Clear date</button>
      </section>` : ""}
      <section class="action-panel" aria-label="Room actions">
        <h3>Room actions</h3>
        ${actionMarkup}
        <p id="action-message" class="action-message" role="status" aria-live="polite"></p>
      </section>
    </div>`;

  roomDetails.querySelector(".close-button").addEventListener("click", () => roomDialog.close());
  roomDetails.querySelector("[data-action='checkout']")?.addEventListener("click", () => {
    runAction(`/api/rooms/${room.room_number}/checkout`, "Guest checked out. Cleaning started.");
  });
  roomDetails.querySelector("[data-action='checkin']")?.addEventListener("click", () => {
    runAction(`/api/rooms/${room.room_number}/checkin`, "Guest checked in.");
  });
  roomDetails.querySelector("#note-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const note = roomDetails.querySelector("#room-note").value.trim();
    if (note) runAction(`/api/rooms/${room.room_number}/notes`, "Note saved.", { note });
  });
  roomDetails.querySelector("#arrival-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const arrivalDateValue = roomDetails.querySelector("#arrival-date").value;
    if (arrivalDateValue) {
      runAction(`/api/rooms/${room.room_number}/next-arrival`, "Next guest date saved.", {
        arrival_date: arrivalDateValue,
      }, "PUT");
    } else if (arrivalDate) {
      runAction(`/api/rooms/${room.room_number}/next-arrival`, "Next guest date cleared.", null, "DELETE");
    } else {
      showActionMessage("Select an arrival date to save.", true);
    }
  });
  const arrivalInput = roomDetails.querySelector("#arrival-date");
  function updateArrivalDisplay() {
    const field = arrivalInput.closest(".arrival-field");
    field.classList.toggle("has-date", Boolean(arrivalInput.value));
    field.querySelector("span").textContent = arrivalInput.value
      ? formatArrivalDate(arrivalInput.value, true) : "Select arrival date";
  }
  arrivalInput?.addEventListener("input", updateArrivalDisplay);
  arrivalInput?.addEventListener("change", updateArrivalDisplay);
  roomDetails.querySelector("[data-action='clear-arrival']")?.addEventListener("click", () => {
    if (saving) return;
    if (arrivalDate) {
      runAction(`/api/rooms/${room.room_number}/next-arrival`, "Next guest date cleared.", null, "DELETE");
    } else {
      arrivalInput.value = "";
      updateArrivalDisplay();
    }
  });
  roomDetails.querySelector("#cleaner-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const cleanerName = roomDetails.querySelector("#cleaner-name").value.trim();
    if (!cleanerName) {
      showActionMessage("Enter a cleaner name to continue.", true);
      return;
    }
    runAction(`/api/rooms/${room.room_number}/turnover/assign`, "Cleaner assignment saved.", {
      cleaner_name: cleanerName,
    });
  });
  roomDetails.querySelector("[data-action='complete']")?.addEventListener("click", () => {
    runAction(`/api/turnovers/${task.id}/complete`, "Room marked clean and ready.");
  });
  roomDetails.querySelectorAll("[data-action='guest-task']").forEach((button) => {
    button.addEventListener("click", () => {
      runAction(`/api/guest-tasks/${button.dataset.taskId}/complete`, "Request marked done.");
    });
  });
  setActionControlsDisabled(saving);
}

function renderGuestTasks(tasks) {
  if (!tasks.length) return "<p>No guest requests.</p>";
  return `<ul class="detail-list guest-task-list">${tasks.map((task) => `
    <li class="guest-task-item"><span>${escapeHtml(task.description)}</span>
      <button class="done-button" data-action="guest-task" data-task-id="${task.id}" type="button">Mark done</button>
    </li>`).join("")}</ul>`;
}

function setActionControlsDisabled(disabled) {
  roomDetails.querySelectorAll("button[data-action]").forEach((button) => {
    button.disabled = disabled;
  });
  const cleanerInput = roomDetails.querySelector("#cleaner-name");
  if (cleanerInput) cleanerInput.disabled = disabled;
  roomDetails.querySelectorAll(".detail-form input").forEach((input) => { input.disabled = disabled; });
}

function showActionMessage(message, isError = false) {
  const messageElement = roomDetails.querySelector("#action-message");
  if (!messageElement) return;
  messageElement.textContent = message;
  messageElement.classList.toggle("error", isError);
}

async function runAction(url, successMessage, body = null, method = "POST") {
  if (saving) return;
  saving = true;
  setActionControlsDisabled(true);
  showActionMessage("Saving…");

  try {
    const response = await fetch(url, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) throw new Error(await responseError(response));
    await loadRooms();
    showActionMessage(successMessage);
  } catch (error) {
    showActionMessage(`Could not save: ${error.message}`, true);
  } finally {
    saving = false;
    setActionControlsDisabled(false);
  }
}

roomDialog.addEventListener("click", (event) => {
  if (event.target === roomDialog) roomDialog.close();
});
retryButton.addEventListener("click", loadRooms);
refreshButton.addEventListener("click", loadRooms);
reviewRetry.addEventListener("click", loadReviewRequests);
notificationRetry.addEventListener("click", loadAiNotifications);
notificationToggle.addEventListener("click", () => {
  notificationsExpanded = !notificationsExpanded;
  notificationContent.hidden = !notificationsExpanded;
  notificationToggle.textContent = notificationsExpanded ? "Hide" : "View";
  notificationToggle.setAttribute("aria-expanded", String(notificationsExpanded));
});
loadRooms();
loadReviewRequests();
loadAiNotifications();
setInterval(() => {
  if (!document.hidden) loadAiNotifications();
}, 15000);
