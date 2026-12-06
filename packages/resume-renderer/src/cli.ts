import { readFile, writeFile } from "node:fs/promises";
import { buildDocx } from "../vendor/docx/src/index";
import { createResumePdfFile } from "../vendor/pdf/src/server";
import { parseResumeData } from "../vendor/schema/src/resume/data";

async function main() {
  const [, , format, inputPath, outputPath] = process.argv;
  if (!format || !inputPath || !outputPath) {
    console.error("Usage: cli.ts <pdf|docx> <input.json> <output>");
    process.exit(2);
  }
  const raw = JSON.parse(await readFile(inputPath, "utf-8"));
  const data = parseResumeData(raw);

  if (format === "pdf") {
    const file = await createResumePdfFile({
      data,
      filename: "resume.pdf",
      template: data.metadata.template,
    });
    const buf = Buffer.from(await file.arrayBuffer());
    await writeFile(outputPath, buf);
    return;
  }

  if (format === "docx") {
    const blob = await buildDocx(data);
    const buf = Buffer.from(await blob.arrayBuffer());
    await writeFile(outputPath, buf);
    return;
  }

  console.error(`Unsupported format: ${format}`);
  process.exit(2);
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : String(err));
  process.exit(1);
});
