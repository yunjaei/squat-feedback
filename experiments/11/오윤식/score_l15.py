"""지정 커밋의 코드로 mp4를 다시 분석해 L15 비교표와 실제 입력 좌표를 보존한다.

실행 인수는 rehearse_l15와 같다. --analyze는 자동으로 적용한다.
"""

from .rehearse_l15 import main


if __name__ == "__main__":
    main(submission=True)
