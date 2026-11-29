import { cp, mkdir, rm } from "node:fs/promises";
const dist = new URL("../dist/", import.meta.url);
if (process.argv[2] === "clean") {
  await rm(dist, { recursive: true, force: true });
  await mkdir(dist, { recursive: true });
} else {
  for (const name of ["manifest.json", "popup.html", "popup.css"])
    await cp(new URL("../" + name, import.meta.url), new URL(name, dist));
}
