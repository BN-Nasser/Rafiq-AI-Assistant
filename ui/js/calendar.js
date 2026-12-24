class CalendarDashboard {
    constructor() {
        this.currentDate = new Date();
        console.log('CalendarDashboard: Current system date is:', new Date());
        console.log('CalendarDashboard: Initializing with:', this.currentDate);
        this.events = [];
        // True when the Google read failed, so the calendar can say so instead
        // of showing a month that looks empty.
        this.eventsFailed = false;
        this.init();
    }

    init() {
        this.setupEventListeners();
        this.render();
    }

    setupEventListeners() {
        document.getElementById('calendar-trigger-btn')?.addEventListener('click', () => this.open());
        document.getElementById('close-calendar-btn')?.addEventListener('click', () => this.close());
        document.getElementById('prev-month')?.addEventListener('click', () => this.changeMonth(-1));
        document.getElementById('next-month')?.addEventListener('click', () => this.changeMonth(1));

        // Modal Closing
        document.querySelector('.close-detail-btn')?.addEventListener('click', () => this.closeDayDetail());
        document.querySelector('.close-form-btn')?.addEventListener('click', () => this.closeAddEvent());
        document.getElementById('cancel-event-btn')?.addEventListener('click', () => this.closeAddEvent());

        // Opening Add Event Form
        document.getElementById('add-event-btn')?.addEventListener('click', () => this.openAddEvent());
        document.querySelector('.quick-add-btn')?.addEventListener('click', () => this.openAddEvent());

        // Saving Event
        document.getElementById('save-event-btn')?.addEventListener('click', () => this.handleSaveEvent());
    }

    openAddEvent(date = null) {
        document.getElementById('add-event-modal').classList.remove('hidden');
        if (date) {
            document.getElementById('event-date').value = date;
        } else {
            document.getElementById('event-date').value = new Date().toISOString().split('T')[0];
        }
    }

    closeAddEvent() {
        document.getElementById('add-event-modal').classList.add('hidden');
    }

    openDayDetail(day, month, year) {
        const modal = document.getElementById('day-detail-modal');
        modal.classList.remove('hidden');

        const date = new Date(year, month, day);
        const dayNames = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
        const monthNames = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

        document.getElementById('detail-day-name').textContent = dayNames[date.getDay()];
        document.getElementById('detail-full-date').textContent = `${monthNames[month]} ${day}, ${year}`;

        // Filter and show events
        const dayEvents = this.events.filter(e => {
            if (!e || !e.start) return false;
            const dStr = e.start.dateTime || e.start.date;
            if (!dStr) return false;
            const eDate = new Date(dStr);
            return eDate.getFullYear() === year && eDate.getMonth() === month && eDate.getDate() === day;
        });

        const container = document.getElementById('day-events-container');
        container.innerHTML = '';

        if (dayEvents.length === 0) {
            const note = this.eventsNote || 'Calendar events could not be checked just now.';
            container.innerHTML = this.eventsFailed
                ? `<p style="color:var(--cc-text-muted); padding:20px; text-align:center;">${note}</p>`
                : '<p style="color:var(--cc-text-muted); padding:20px; text-align:center;">No events for this day.</p>';
        } else {
            // The list is real (it may hold device-only events) but Google was
            // not read, so say that above it.
            if (this.eventsFailed) {
                const note = this.eventsNote || 'Calendar events could not be checked just now.';
                container.innerHTML = `<p style="color:var(--cc-text-muted); font-style:italic;">${note}</p>`;
            }
            dayEvents.forEach(e => {
                const time = e.start.dateTime ? new Date(e.start.dateTime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : 'All Day';
                const div = document.createElement('div');
                div.className = 'calendar-event-card';
                div.innerHTML = `
                    <h4>${e.summary}</h4>
                    <p>${e.description || 'No description'}</p>
                    <span class="calendar-event-time">${time}</span>
                `;
                container.appendChild(div);
            });
        }

        // Store selected date for quick add
        this.selectedDateForAdd = new Date(year, month, day).toISOString().split('T')[0];
    }

    closeDayDetail() {
        document.getElementById('day-detail-modal').classList.add('hidden');
    }

    async handleSaveEvent() {
        const title = document.getElementById('event-title').value;
        const date = document.getElementById('event-date').value;
        const time = document.getElementById('event-time').value;
        const desc = document.getElementById('event-desc').value;

        if (!title || !date) {
            showToast('Please enter at least a title and date.', 'error');
            return;
        }

        const btn = document.getElementById('save-event-btn');
        const originalText = btn.textContent;
        btn.textContent = 'Scheduling...';
        btn.disabled = true;

        try {
            // The backend has no "create event" route yet, so the event is kept on
            // this device only (localStorage) and merged in by fetchEvents().
            const local = JSON.parse(localStorage.getItem('rafiq_local_events') || '[]');
            const startIso = new Date(`${date}T${time || '09:00'}`).toISOString();
            local.push({ id: `local_${Date.now()}`, summary: title, title, description: desc,
                         start: { dateTime: startIso }, local: true });
            localStorage.setItem('rafiq_local_events', JSON.stringify(local));

            showToast(`Event "${title}" saved on this device. It is not synced to Google Calendar yet.`, 'info');
            this.closeAddEvent();
            this.closeDayDetail();

            // Refresh list
            await this.fetchEvents();
            this.render();

            // Clear form
            document.getElementById('event-title').value = '';
            document.getElementById('event-desc').value = '';
        } catch (e) {
            showToast('Failed to save event.', 'error');
        } finally {
            btn.textContent = originalText;
            btn.disabled = false;
        }
    }

    async open() {
        document.getElementById('calendar-modal').classList.remove('hidden');
        await this.fetchEvents();
        this.render();
    }

    close() {
        document.getElementById('calendar-modal').classList.add('hidden');
    }

    changeMonth(offset) {
        this.currentDate.setMonth(this.currentDate.getMonth() + offset);
        console.log('CalendarDashboard: Month changed to:', this.currentDate);
        this.render();
    }

    async fetchEvents() {
        const local = JSON.parse(localStorage.getItem('rafiq_local_events') || '[]');
        this.eventsFailed = false;
        this.eventsNote = '';
        try {
            console.log('CalendarDashboard: Fetching events...');
            const res = await window.api.getCalendarEvents();
            // A failed read is not an empty calendar: the route answers one with
            // a code, never a list, because an empty list drew a month with
            // nothing in it and said "No events" as if that were the truth.
            if (Array.isArray(res)) {
                this.events = res.concat(local);
                console.log(`CalendarDashboard: Successfully fetched ${this.events.length} events`);
                return;
            }
            this.eventsFailed = true;
            this.eventsNote = (res && res.error === 'calendar_not_connected')
                ? 'Google Calendar is not connected, so its events are not shown.'
                : 'Calendar events could not be checked just now.';
        } catch (e) {
            console.error('CalendarDashboard: API Fetch Error:', e);
            this.eventsFailed = true;
            this.eventsNote = 'Calendar events could not be checked just now.';
        } finally {
            // Keep what is real: the events saved on this device.
            if (this.eventsFailed) this.events = local;
        }
    }

    _uncheckedNote() {
        const text = this.eventsNote || 'Calendar events could not be checked just now.';
        return `<p style="color:var(--cc-text-muted); font-style:italic;">${text}</p>`;
    }

    render() {
        console.log('CalendarDashboard: Starting render cycle');
        this.renderHeader();
        this.renderGrid();
        this.renderDailyEvents();
    }

    renderHeader() {
        const monthNames = ["January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"];

        const monthYearStr = `${monthNames[this.currentDate.getMonth()]} ${this.currentDate.getFullYear()}`;
        document.getElementById('current-month-year').textContent = monthYearStr;

        const todayStr = new Intl.DateTimeFormat('en-US', { dateStyle: 'full' }).format(new Date());
        document.getElementById('calendar-today-date').textContent = todayStr;
    }

    renderGrid() {
        const grid = document.getElementById('calendar-grid');
        if (!grid) return;
        grid.innerHTML = '';

        const year = this.currentDate.getFullYear();
        const month = this.currentDate.getMonth();
        console.log(`CalendarDashboard: Rendering grid for ${month + 1}/${year}`);

        const firstDay = new Date(year, month, 1).getDay();
        const daysInMonth = new Date(year, month + 1, 0).getDate();

        console.log(`CalendarDashboard: Month stats - firstDayIdx: ${firstDay}, daysInMonth: ${daysInMonth}`);

        // 1. Prev Month
        const prevMonthLastDay = new Date(year, month, 0).getDate();
        for (let i = firstDay - 1; i >= 0; i--) {
            const dayNum = prevMonthLastDay - i;
            const dayEl = document.createElement('div');
            dayEl.className = 'calendar-day other-month';
            dayEl.innerHTML = `<span class="calendar-day-num">${dayNum}</span>`;
            grid.appendChild(dayEl);
        }

        // 2. Current Month
        const today = new Date();
        const todayString = today.toDateString();

        console.log(`CalendarDashboard: Starting current month loop for ${daysInMonth} days`);
        for (let i = 1; i <= daysInMonth; i++) {
            try {
                const dayDate = new Date(year, month, i);
                const isToday = dayDate.toDateString() === todayString;

                const dayEl = document.createElement('div');
                dayEl.className = `calendar-day ${isToday ? 'today' : ''}`;

                // ADD CLICK LISTENER
                dayEl.addEventListener('click', () => this.openDayDetail(i, month, year));

                // Filter events safely
                let dayEvents = [];
                try {
                    if (Array.isArray(this.events) && this.events.length > 0) {
                        dayEvents = this.events.filter(e => {
                            if (!e || !e.start) return false;
                            const dStr = e.start.dateTime || e.start.date;
                            if (!dStr) return false;
                            const eDate = new Date(dStr);
                            return eDate.getFullYear() === year && eDate.getMonth() === month && eDate.getDate() === i;
                        });
                    }
                } catch (filterErr) {
                    console.error(`CalendarDashboard: Filter error on day ${i}:`, filterErr);
                }

                dayEl.innerHTML = `
                    <span class="calendar-day-num">${i}</span>
                    <div class="calendar-day-events">
                        ${dayEvents.slice(0, 3).map(e => `<div class="event-label" title="${e.summary}">${e.summary}</div>`).join('')}
                        ${dayEvents.length > 3 ? `<div class="event-dot"></div>` : ''}
                    </div>
                `;
                grid.appendChild(dayEl);
            } catch (dayErr) {
                console.error(`CalendarDashboard: Error rendering day ${i}:`, dayErr);
            }
        }
        console.log('CalendarDashboard: Current month loop complete');
        console.log('CalendarDashboard: Current month loop complete');

        // 3. Next Month fill
        const currentCells = grid.children.length;
        const totalTarget = 42;
        for (let i = 1; i <= (totalTarget - currentCells); i++) {
            const dayEl = document.createElement('div');
            dayEl.className = 'calendar-day other-month';
            dayEl.innerHTML = `<span class="calendar-day-num">${i}</span>`;
            grid.appendChild(dayEl);
        }

        grid.style.gridTemplateRows = 'repeat(6, 1fr)';
        console.log('CalendarDashboard: Grid render complete');
    }

    renderDailyEvents() {
        const container = document.getElementById('calendar-daily-events');
        if (!container) return;
        container.innerHTML = '';

        const today = new Date();
        const todayEvents = (this.events || []).filter(e => {
            if (!e.start || (!e.start.dateTime && !e.start.date)) return false;
            const eDate = new Date(e.start.dateTime || e.start.date);
            return eDate.toDateString() === today.toDateString();
        });

        if (todayEvents.length === 0) {
            container.innerHTML = this.eventsFailed
                ? this._uncheckedNote()
                : '<p style="color:var(--cc-text-muted); font-style:italic;">No events scheduled for today.</p>';
            return;
        }
        if (this.eventsFailed) container.innerHTML = this._uncheckedNote();

        todayEvents.forEach(e => {
            const startTime = e.start.dateTime ? new Date(e.start.dateTime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : 'All Day';
            const card = document.createElement('div');
            card.className = 'calendar-event-card';
            card.innerHTML = `
                <h4>${e.summary}</h4>
                <p>${e.description || 'No description'}</p>
                <span class="calendar-event-time">${startTime}</span>
            `;
            container.appendChild(card);
        });
    }
}

window.calendarDashboard = new CalendarDashboard();
