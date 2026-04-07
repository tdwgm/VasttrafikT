const API_BASE = '/api';

const fetchJson = async (endpoint) => {
    try {
        const res = await fetch(`${API_BASE}${endpoint}`);
        if (!res.ok) throw new Error(`API Error: ${res.status}`);
        return await res.json();
    } catch (err) {
        console.error('Fetch error:', err);
        throw err;
    }
};

export const searchStops = async (query) => {
    if (!query || query.length < 2) return [];
    try {
        const data = await fetchJson(`/stops?q=${encodeURIComponent(query)}`);
        return data.results || [];
    } catch (e) {
        return [];
    }
};

export const getDepartures = async (gid) => {
    try {
        const data = await fetchJson(`/departures/${gid}`);
        return data;
    } catch (e) {
        console.error(e);
        return { error: 'Kunde inte hämta avgångar' };
    }
};

export const getJourneys = async (from, to, time, date, dateTimeRelatesTo) => {
    try {
        let url = `/journeys?from=${from}&to=${to}`;
        if (time) url += `&time=${encodeURIComponent(time)}`;
        if (date) url += `&date=${encodeURIComponent(date)}`;
        if (dateTimeRelatesTo) url += `&dateTimeRelatesTo=${encodeURIComponent(dateTimeRelatesTo)}`;
        const data = await fetchJson(url);
        return data.journeys || [];
    } catch (e) {
        console.error(e);
        return [];
    }
};
