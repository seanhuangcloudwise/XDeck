# Image Replication Workflow (Phase 1)

Phase 1 delivers a white-canvas MVP:
- no dependency on diagram-domain
- no custom template/master dependency
- supports four element kinds in IR: shape / picture / text_box / connector
- supports fallback mode: input image -> picture slide

## CLI

Use shared entry:

```bash
python generate.py --replicate --replicate-ir <ir.json> --output <out.pptx>
python generate.py --replicate --replicate-input <img1> <img2> --output <out.pptx>
```
