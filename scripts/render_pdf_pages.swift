// Render pages of a PDF to PNG, for reading scans whose OCR is poor.
// macOS only (PDFKit). Usage: swift scripts/render_pdf_pages.swift PDF OUTDIR PAGE...
import PDFKit
import AppKit
let args = CommandLine.arguments
let doc = PDFDocument(url: URL(fileURLWithPath: args[1]))!
let out = args[2]
for p in args[3...] {
  let n = Int(p)!
  let page = doc.page(at: n-1)!
  let box = page.bounds(for: .mediaBox)
  let scale: CGFloat = 1.6
  let img = page.thumbnail(of: NSSize(width: box.width*scale, height: box.height*scale), for: .mediaBox)
  let tiff = img.tiffRepresentation!
  let rep = NSBitmapImageRep(data: tiff)!
  let png = rep.representation(using: .png, properties: [:])!
  try! png.write(to: URL(fileURLWithPath: "\(out)/p\(n).png"))
}
