"""매트 구성 가려내기 시험. 상표 이름은 지어낸 것이다."""

import pytest

from morning.match import judge_mat

FULL = "테슬라 모델Y 주니퍼 TPE 바닥매트 트렁크 프렁크 풀세트"


@pytest.mark.parametrize(
    "name",
    [
        FULL,
        "가나다 모델 Y 쥬니퍼 발매트 트렁크매트 프렁크매트 하부",
        "모델Y 주니퍼 풀세트 발매트 트렁크매트 시트백 프렁크매트 하부",
        FULL + " 3 9PCS Full S",
    ],
)
def test_judge_mat_full_set(name: str) -> None:
    assert judge_mat(name).verdict == "맞음"


@pytest.mark.parametrize(
    "name",
    [
        "[중고] " + FULL,
        "테슬라 모델Y 2022 바닥매트 트렁크 프렁크 풀세트",
        "테슬라 모델Y L 바닥매트 트렁크 프렁크 풀세트",
        FULL + " 모델3하이랜드 4종",
        FULL + " 프렁크매트",
        FULL + " 2열 등받이 매트",
        FULL + " 트렁크매트하단",
        FULL + " 매트 1개",
        FULL + " 8 Trunk Mat f",
        FULL + " RHD-7PCS set",
        "테슬라 모델Y 주니퍼 TPE 트렁크 매트 등받이 프렁크 4종 풀세트",
    ],
)
def test_judge_mat_wrong_item(name: str) -> None:
    assert judge_mat(name).verdict == "아님"


@pytest.mark.parametrize(
    "name", ["테슬라 모델Y 주니퍼 TPE 바닥매트 풀세트", FULL + " 3 For", FULL + " 블랙 1"]
)
def test_judge_mat_unclear(name: str) -> None:
    assert judge_mat(name).verdict == "모름"


def test_judge_mat_gives_reason() -> None:
    assert "프렁크" in judge_mat("테슬라 모델Y 주니퍼 바닥매트 트렁크 세트").reason
