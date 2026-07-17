const express = require('express');
const path = require('path');
const app = express();
const PORT = process.env.PORT || 3000;

// Serve static files from the current directory
app.use(express.static(path.join(__dirname)));
app.use(express.json());

app.get('/', (req, res) => {
    res.sendFile(path.join(__dirname, 'index.html'));
});

// Proxy endpoint for Groq API calls to bypass browser CORS policy
app.post('/api/groq', async (req, res) => {
    try {
        const apiKey = req.headers['x-api-key'] || process.env.GROQ_API_KEY;
        if (!apiKey) {
            return res.status(400).json({
                error: {
                    message: 'Groq API Key is missing. Please add your Groq API Key in the settings panel.'
                }
            });
        }

        const response = await fetch('https://api.groq.com/openai/v1/chat/completions', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${apiKey}`
            },
            body: JSON.stringify(req.body)
        });

        const data = await response.json();
        if (!response.ok) {
            return res.status(response.status).json(data);
        }
        res.json(data);
    } catch (error) {
        console.error('Error in /api/groq proxy:', error);
        res.status(500).json({
            error: {
                message: 'Failed to communicate with Groq API: ' + error.message
            }
        });
    }
});

// A simple backend API endpoint to fulfill the "backend code" requirement
app.get('/api/status', (req, res) => {
    res.json({
        status: 'online',
        message: 'MitraIDE — मित्र Backend is running normally. Face API models are served statically.'
    });
});

// ─── Code Execution (Run Code) ────────────────────────────────────────────
// Runs JavaScript, Python, C++, and C via Judge0 CE's free public API
// (https://ce.judge0.com) — no Docker or local setup required, so this works
// out of the box on free-tier hosts (Render, Railway, Vercel, etc.).
// Note: the public endpoint is rate-limited (~5 req/sec) and best suited for
// classroom/demo use. To remove that limit later, self-host Judge0 (see
// README.md) and point JUDGE0_URL at your own instance.
const JUDGE0_URL = process.env.JUDGE0_URL || 'https://ce.judge0.com';
const JUDGE0_LANGUAGE_IDS = {
    javascript: 63, // JavaScript (Node.js)
    python: 71,     // Python 3
    cpp: 54,        // C++ (GCC)
    c: 50,          // C (GCC)
};

app.post('/api/execute', async (req, res) => {
    const { language, code, stdin = '' } = req.body || {};

    if (!language || !JUDGE0_LANGUAGE_IDS[language]) {
        return res.status(400).json({
            error: `Unsupported language for execution. Supported: ${Object.keys(JUDGE0_LANGUAGE_IDS).join(', ')}`,
        });
    }
    if (typeof code !== 'string' || code.length === 0) {
        return res.status(400).json({ error: 'code must be a non-empty string' });
    }
    if (code.length > 100000) {
        return res.status(400).json({ error: 'code too large' });
    }

    try {
        const submitRes = await fetch(`${JUDGE0_URL}/submissions?base64_encoded=true&wait=true`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                language_id: JUDGE0_LANGUAGE_IDS[language],
                source_code: Buffer.from(code, 'utf8').toString('base64'),
                stdin: Buffer.from(stdin, 'utf8').toString('base64'),
            }),
        });

        const data = await submitRes.json();
        if (!submitRes.ok) {
            return res.status(502).json({ error: 'Execution service error', details: data });
        }

        const decode = (b64) => (b64 ? Buffer.from(b64, 'base64').toString('utf8') : '');
        const statusId = data.status ? data.status.id : null; // 3 = Accepted, 5 = Time Limit Exceeded, 6 = Compile Error
        const stderr = decode(data.stderr) || decode(data.compile_output);

        res.json({
            stdout: decode(data.stdout),
            stderr,
            exitCode: statusId === 3 ? 0 : 1,
            timedOut: statusId === 5,
        });
    } catch (err) {
        console.error('Error in /api/execute:', err);
        res.status(500).json({ error: "Couldn't reach the execution service: " + err.message });
    }
});

app.listen(PORT, () => {
    console.log(`================================`);
    console.log(`🌿 MitraIDE — मित्र Server is running`);
    console.log(`🚀 http://localhost:${PORT}`);
    console.log(`================================`);
});
