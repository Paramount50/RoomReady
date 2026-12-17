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

let rooms = [];
let selectedRoomNumber = null;
let hasLoaded = false;
let saving = false;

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
  return room.status === "occupied" ? "Guest in room" : "Ready for next guest";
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
        row.innerHTML = `
          <span><span class="room-number">Room ${room.room_number}</span>
          <span class="room-subtitle">${escapeHtml(roomSubtitle(room))}</span></span>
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
      <section class="detail-section">
        <h3>Guest requests</h3>
        ${renderList(room.open_guest_tasks || [], (item) => item.description, "No guest requests.")}
      </section>
      <section class="detail-section">
        <h3>Notes</h3>
        ${renderList(room.notes || [], (item) => item.note, "No notes.")}
        <form id="note-form" class="action-form detail-form">
          <input id="room-note" name="note" maxlength="500" placeholder="Add a note" aria-label="Add a note" required>
          <button class="secondary-action" data-action="note" type="submit">Save note</button>
        </form>
      </section>
      <section class="detail-section">
        <h3>Next guest</h3>
        <p>${arrivalDate ? escapeHtml(arrivalDate) : "Set an arrival date."}${room.arrival_priority?.is_today ? " · Arrives today" : ""}</p>
        <form id="arrival-form" class="action-form detail-form">
          <input id="arrival-date" name="arrival_date" type="date" aria-label="Arrival date" value="${arrivalDate || ""}" required>
          <button class="secondary-action" data-action="arrival" type="submit">Save date</button>
        </form>
      </section>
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
  setActionControlsDisabled(saving);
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
loadRooms();
