const express = require('express');
const multer = require('multer');
const puppeteer = require('puppeteer');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { pathToFileURL } = require('url');

const app = express();
const PORT = 8000;
const UPLOAD_DIR = path.join(__dirname, 'uploads');

const LAUNCH_ARGS = [
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--use-gl=swiftshader",
                "--hide-scrollbars",
                "--in-process-gpu",
                "--js-flags=--jitless",
                "--disable-zero-copy",
                "--disable-gpu-memory-buffer-compositor-resources",
                "--disable-extensions",
                "--disable-plugins",
                "--mute-audio",
                "--renderer-process-limit=1",
                "--no-zygote",
                "--no-sandbox"
            ];

function launchBrowser() {
    return puppeteer.launch({
        args: LAUNCH_ARGS,
        headless: "new"
    });
}

// Configure Multer for file storage
const storage = multer.diskStorage({
    destination: (req, file, cb) => {
        fs.mkdirSync(UPLOAD_DIR, { recursive: true });
        cb(null, UPLOAD_DIR);
    },
    filename: (req, file, cb) => {
        const ext = path.extname(file.originalname);
        cb(null, `${file.fieldname}-${Date.now()}-${crypto.randomBytes(4).toString('hex')}${ext}`);
    }
});

const upload = multer({ storage });

app.use(express.json());

app.get('/', (req, res) => {
    res.send("The server is up!");
});

app.post('/upload/:width/:height', upload.single('file'), async (req, res) => {
    const file = req.file;
    const filePath = file && file.path;
    let browser;
    try {
        const width = parseInt(req.params.width);
        const height = parseInt(req.params.height);

        // Validation: Check dimensions and that the upload is an HTML file
        if (!width || !height || width < 1 || height < 1) {
            return res.status(400).send("Provide numeric width and height.");
        }
        if (!file || !file.originalname.toLowerCase().endsWith('.html')) {
            return res.status(400).send("Please upload a valid .html file.");
        }

        browser = await launchBrowser();
        const page = await browser.newPage();
        await page.setViewport({ width, height });
        await page.goto(pathToFileURL(filePath).href, { waitUntil: 'networkidle0', timeout: 30000 });

        const screenshotBuffer = await page.screenshot({
            type: 'png',
            fullPage: false,
            captureBeyondViewport: false
        });

        res.set('Content-Type', 'image/png');
        res.send(screenshotBuffer);
    } catch (error) {
        console.error(error);
        res.status(500).send("Internal Server Error");
    } finally {
        if (browser) await browser.close().catch(() => {});
        if (filePath) fs.rmSync(filePath, { force: true });
    }
});

// Screenshot a remote URL (used by the InkyPi screenshot plugin)
app.post('/screenshot/:width/:height', async (req, res) => {
    let browser;
    try {
        const width = parseInt(req.params.width);
        const height = parseInt(req.params.height);
        const target = req.body && req.body.url;

        if (!width || !height || typeof target !== 'string') {
            return res.status(400).send("Provide numeric width/height and a JSON body with a url.");
        }

        let parsed;
        try {
            parsed = new URL(target);
        } catch (e) {
            return res.status(400).send("Invalid url.");
        }
        if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
            return res.status(400).send("Only http and https urls are supported.");
        }

        browser = await launchBrowser();
        const page = await browser.newPage();
        await page.setViewport({ width, height });
        await page.goto(parsed.href, { waitUntil: 'networkidle0', timeout: 30000 });

        const screenshotBuffer = await page.screenshot({
            type: 'png',
            fullPage: false,
            captureBeyondViewport: false
        });

        res.set('Content-Type', 'image/png');
        res.send(screenshotBuffer);
    } catch (error) {
        console.error(error);
        res.status(500).send("Internal Server Error");
    } finally {
        if (browser) await browser.close().catch(() => {});
    }
});

app.listen(PORT, '0.0.0.0', () => {
    console.log(`Server running on http://localhost:${PORT}`);
});