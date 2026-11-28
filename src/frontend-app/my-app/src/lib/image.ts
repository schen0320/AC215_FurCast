// src/lib/image.ts
// 把用户选的照片缩小并转成 data URL（"data:image/jpeg;base64,..." 形式的字符串）
//
// 为什么要这样做：
//   之前用 URL.createObjectURL 生成的是“临时地址”，刷新页面就失效，没法存进草稿
//   data URL 是图片内容本身，可以存进 localStorage，刷新后还能显示
// 为什么要缩小：
//   手机照片一张 3–5 MB，而 localStorage 一共只有约 5 MB
//   缩到最长边 800px、JPEG 质量 0.8，一张大约 60–150 KB
// 接后端后：照片会上传到服务器，草稿里只存服务器返回的 URL，就不需要这一步了

export async function fileToResizedDataUrl(file: File, maxSize = 800, quality = 0.8): Promise<string> {
  // 1. 把文件读成浏览器能解码的图片
  const bitmap = await createImageBitmap(file);

  // 2. 按比例缩小（本来就小的图不放大）
  const scale = Math.min(1, maxSize / Math.max(bitmap.width, bitmap.height));
  const width = Math.round(bitmap.width * scale);
  const height = Math.round(bitmap.height * scale);

  // 3. 画到一个看不见的 canvas 上，再导出成 JPEG
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Could not process image.");
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();

  return canvas.toDataURL("image/jpeg", quality);
}
