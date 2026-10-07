# 실험 결과물

주차별 실험·조사 결과물(코드, 메모, 캡처, CSV)을 PR로 올리는 곳이다. 규칙은 [로드맵의 진행 방식](../docs/04-roadmap.md#진행-방식)을 따른다.

## 폴더 규칙

`experiments/주차/내이름/` 아래에 올린다. 주차는 두 자리 숫자로 쓴다.

```text
experiments/
  06/
    노지연/   pose_to_csv.py, 01_normal.csv, 메모.md
    오윤식/   learnopencv-결과.md, 캡처.png
  07/
    서준영/   snowforce3-log.csv
```

폴더가 없으면 내가 처음 파일을 올릴 때 만들면 된다.

## 올리면 안 되는 것

- **영상 파일**(`.mp4`, `.mov` 등): 공유 폴더에 둔다. 저장소의 `.gitignore`에 영상 확장자를 넣어 두어서, 실수로 넣어도 Git이 무시한다.
