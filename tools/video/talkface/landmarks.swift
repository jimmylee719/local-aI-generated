import Vision
import AppKit
for p in CommandLine.arguments.dropFirst() {
  guard let im=NSImage(contentsOfFile:p), let cg=im.cgImage(forProposedRect:nil,context:nil,hints:nil) else {continue}
  let r=VNDetectFaceLandmarksRequest(); try? VNImageRequestHandler(cgImage:cg).perform([r])
  let W=CGFloat(cg.width),H=CGFloat(cg.height)
  print(p.split(separator:"/").last!, r.results?.count ?? 0)
  for f in r.results ?? [] { let b=f.boundingBox
    print(" box",Int(b.minX*W),Int((1-b.maxY)*H),Int(b.width*W),Int(b.height*H),"conf",f.confidence)
    if let l=f.landmarks { for (n,g) in [("innerLips",l.innerLips),("outerLips",l.outerLips),("leftEye",l.leftEye),("rightEye",l.rightEye),("leftBrow",l.leftEyebrow)] { if let g=g { print("  ",n,g.pointsInImage(imageSize:CGSize(width:W,height:H)).map{"(\(Int($0.x)),\(Int(H-$0.y)))"}.joined(separator:" ")) } } } }
}
