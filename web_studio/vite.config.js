import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import fs from "fs";
import path from "path";

function projectDataPlugin() {
  return {
    name: "salma-project-data",
    configureServer(server) {
      server.middlewares.use("/api/studio-data", (req, res) => {
        res.setHeader("Content-Type", "application/json; charset=utf-8");
        const planPath = "E:\\Salma_AI_OS\\publish_plan.json";
        const playbookPath = "E:\\Salma_AI_OS\\pro_creator_playbook.json";
        const readyDir = "E:\\Salma_AI_OS\\videos\\ready_shorts";

        let plan = {};
        let playbook = {};
        let clips = [];

        try {
          if (fs.existsSync(planPath)) {
            plan = JSON.parse(fs.readFileSync(planPath, "utf8"));
          }
        } catch {}

        try {
          if (fs.existsSync(playbookPath)) {
            playbook = JSON.parse(fs.readFileSync(playbookPath, "utf8"));
          }
        } catch {}

        try {
          if (fs.existsSync(readyDir)) {
            clips = fs
              .readdirSync(readyDir)
              .filter((f) => f.toLowerCase().endsWith(".mp4"))
              .map((f) => {
                const full = path.join(readyDir, f);
                const st = fs.statSync(full);
                return {
                  name: f,
                  path: full,
                  sizeMb: Number((st.size / (1024 * 1024)).toFixed(2)),
                  updatedAt: st.mtime.toISOString()
                };
              })
              .sort((a, b) => new Date(b.updatedAt) - new Date(a.updatedAt));
          }
        } catch {}

        res.end(JSON.stringify({ plan, playbook, clips }));
      });
    }
  };
}

export default defineConfig({
  plugins: [react(), projectDataPlugin()]
});
