"""마스크온 학습 데이터 생성기. 모든 값은 난수로 만든 가짜다. 표준 라이브러리만 쓴다.

출력(JSON Lines): {"text": 문장, "label": 글자별 분류 번호 문자열, "meta": {...}}
이름 글자를 미등록 글자로 바꾸는 처리(15%)는 학습 단계(train.py)에서 한다.
"""
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

LABELS = ["일반", "전화번호", "이메일", "주민등록번호", "계좌번호", "이름"]
O, PHONE, EMAIL, RRN, ACCOUNT, NAME = range(6)
MAX_LEN = 160
ROOT = Path(__file__).resolve().parent.parent

# ───────────────────────── 조사 ─────────────────────────
def josa(word, kind):
    c = word[-1]
    if "가" <= c <= "힣":
        jong = (ord(c) - 0xAC00) % 28
        has, rieul = jong != 0, jong == 8
    else:
        has, rieul = c in "013678lmnLMN", c in "178lL"
    if kind == "으로":
        return "으로" if has and not rieul else "로"
    pairs = {"을": ("을", "를"), "은": ("은", "는"), "이": ("이", "가")}
    if kind in pairs:
        return pairs[kind][0 if has else 1]
    return kind


# ───────────────────────── 가짜 값 ─────────────────────────
SURNAMES = list("김이박최정강조윤장임한오서신권황안송전홍유고문양손배백허남심노하곽성차주우구민류나진지엄채원천방공현함변염여추도소석선설마길연위표명기반라왕금옥육인맹제모탁국어은편용") + \
    ["남궁", "황보", "제갈", "선우", "독고", "사공", "서문"]
SURNAME_WEIGHTS = [21, 15, 8, 5, 5] + [2] * 20 + [1] * (len(SURNAMES) - 25)
GIVEN = list(
    "민서준우지현수영호진성재은혜정미경희선주연아윤하도시원태동상승훈철환석규혁찬빈채예다나라리린율솔별슬빛결온유인"
    "소효숙순자옥란화향춘복덕길남식섭용웅종중창천청충치택표필학한해행헌형홍후휘흥강건겸경계고관광교구국군권귀균근금기"
    "남녕노단달담대덕두락람래량려련렬령례로록룡류륜률름림마만말매명모목무문묵범법벽병보복본봉부분비산삼샘서석설섬세송"
    "숙순술습승시신실심안애양언엄여역열염엽영오옥완왕외요용우욱운웅월위유육윤융을음응의이익인일임자작잔장재전점접정제"
    "조존종좌주죽준중지직진집차찬창채천철첨청초촌총최추춘출충취치친칠침쾌타탁탄탐태택토통파판팔패팽편평포표품풍피필하"
    "학한할함합항해행향허헌혁현협형혜호홍화확환활황회효후훈훤휘휴흔흘흠흥희힘늘봄얼울샛들꽃")


def name():
    s = random.choices(SURNAMES, SURNAME_WEIGHTS)[0]
    n = random.choices([1, 2, 3], [6, 92, 2])[0]
    return s + "".join(random.choice(GIVEN if random.random() < 0.7 else MORE_GIVEN) for _ in range(n))


def digits(n):
    return "".join(random.choice("0123456789") for _ in range(n))


KOR = ["공", "일", "이", "삼", "사", "오", "육", "칠", "팔", "구"]


def korean(s):
    zero = random.choice(["공", "공", "영"])
    return "".join((zero if c == "0" else KOR[int(c)]) if c.isdigit() else c for c in s)


def style_number(groups, base="-"):
    """숫자 묶음을 표기한다. 절반은 기본 표기, 절반은 변형 표기."""
    if random.random() < 0.5:
        return base.join(groups), False
    kind = random.choice(["space", "dot", "none", "korean", "korean_mix", "loose"])
    if kind == "space":
        return " ".join(groups), True
    if kind == "dot":
        return ".".join(groups), True
    if kind == "none":
        return "".join(groups), True
    if kind == "korean":
        sep = random.choice(["-", " ", "", " 다시 "])
        return sep.join(korean(g) for g in groups), True
    if kind == "korean_mix":
        sep = random.choice(["-", " "])
        return sep.join(korean(g) if random.random() < 0.5 else g for g in groups), True
    return random.choice([" - ", " - ", " . ", "_", "/", "~", "–", "–", "－"]).join(groups), True


def phone_groups():
    r = random.random()
    if r < 0.75:
        return ["010", digits(4), digits(4)]
    if r < 0.80:
        return [random.choice(["011", "016", "017", "019"]), digits(random.choice([3, 4])), digits(4)]
    if r < 0.88:
        return ["02", digits(random.choice([3, 4])), digits(4)]
    if r < 0.96:
        area = random.choice("31 32 33 41 42 43 44 51 52 53 54 55 61 62 63 64".split())
        return ["0" + area, digits(random.choice([3, 4])), digits(4)]
    return [random.choice(["070", "050"]), digits(4), digits(4)]


def phone():
    g = phone_groups()
    r = random.random()
    if r < 0.04:
        return f"({g[0]}) {g[1]}-{g[2]}", True
    if r < 0.07:
        return f"+82 {g[0][1:]}-{g[1]}-{g[2]}", True
    if r < 0.09:
        return f"{g[0]}){g[1]}-{g[2]}", True
    return style_number(g)


def word(a, b):
    parts = ["min", "seo", "jun", "woo", "ji", "hyun", "su", "young", "ho", "jin", "kim", "lee", "park", "choi", "jung",
             "sky", "blue", "star", "happy", "love", "dev", "cs", "info", "sales", "hong", "yoon", "eun", "ha", "na", "bo"]
    if random.random() < 0.6:
        s = "".join(random.choice(parts) for _ in range(random.randint(1, 2)))
    else:
        s = "".join(random.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(random.randint(a, b)))
    return s


def email():
    local = word(3, 9)
    r = random.random()
    if r < 0.3:
        local += random.choice([".", "_", "-"]) + word(2, 6)
    if random.random() < 0.55:
        local += digits(random.randint(1, 4))
    domain = random.choice(["naver.com", "gmail.com", "daum.net", "hanmail.net", "kakao.com", "nate.com", "outlook.com",
                            "icloud.com", "example.com", "example.co.kr", "test.org"]) if random.random() < 0.7 else \
        word(3, 8) + random.choice([".com", ".co.kr", ".net", ".kr", ".org", ".or.kr", ".ac.kr", ".io"])
    if random.random() < 0.5:
        return f"{local}@{domain}", False
    kind = random.choice(["spaced", "golbaeng", "at", "upper", "allupper", "kordot"])
    if kind == "allupper":
        return f"{local}@{domain}".upper(), True
    if kind == "spaced":
        return f"{local} @ {domain}", True
    if kind == "golbaeng":
        return f"{local}{random.choice([' 골뱅이 ', '골뱅이'])}{domain}", True
    if kind == "at":
        return f"{local}{random.choice(['(at)', '[at]', ' at ', '＠'])}{domain}", True
    if kind == "upper":
        return f"{local.capitalize()}@{domain.upper()}", True
    return f"{local}@{domain.replace('.', random.choice([' 점 ', '(점)', ' . ']))}", True


def rrn_groups():
    year = random.randint(1940, 2025)
    front = f"{year % 100:02d}{random.randint(1, 12):02d}{random.randint(1, 28):02d}"
    first = random.choice("12" if year < 2000 else "34")
    if random.random() < 0.05:
        first = random.choice("5678")
    return [front, first + digits(6)]


def rrn():
    return style_number(rrn_groups())


def account_groups():
    shape = random.choice([(3, 2, 6), (3, 3, 6), (6, 2, 6), (4, 3, 6), (3, 6, 5), (4, 2, 7), (3, 4, 4, 2),
                           (3, 6, 2, 3), (4, 4, 4), (3, 12), (6, 8), (3, 2, 4, 3), (2, 2, 6), (4, 2, 6, 1)])
    return [digits(n) for n in shape]


def account():
    return style_number(account_groups())


MAKERS = {PHONE: phone, EMAIL: email, RRN: rrn, ACCOUNT: account,
          NAME: lambda: ((" ".join(n), True) if random.random() < 0.03 else (n, False)) if (n := name()) else None}

BANKS = ["국민은행", "신한은행", "우리은행", "하나은행", "농협", "기업은행", "카카오뱅크", "토스뱅크", "새마을금고", "우체국", "부산은행", "대구은행"]


# ───────────────────────── 개인정보가 아닌 숫자 ─────────────────────────
def date():
    y, m, d = random.randint(2019, 2027), random.randint(1, 12), random.randint(1, 28)
    return random.choice([f"{y}-{m:02d}-{d:02d}", f"{y}.{m}.{d}", f"{y}년 {m}월 {d}일", f"{m}월 {d}일",
                          f"{m}/{d}", f"{y}{m:02d}{d:02d}"])


def money():
    v = random.randint(1, 9999) * random.choice([10, 100, 1000])
    return random.choice([f"{v:,}원", f"{v}원", f"{random.randint(1, 900)}만 원", f"₩{v:,}", f"{v:,}"])


def distractor():
    """(머리글, 값)"""
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ"
    pre = "".join(random.choice(letters) for _ in range(random.randint(1, 3)))
    kind = random.choice(["order", "biz", "serial", "date", "money", "count", "invoice", "member", "time"])
    if kind == "order":
        return "주문번호", random.choice([f"{pre}-{digits(8)}", f"{pre}{digits(10)}", f"2026{digits(8)}", f"{digits(8)}-{digits(6)}", digits(12)])
    if kind == "biz":
        return "사업자등록번호", random.choice([f"{digits(3)}-{digits(2)}-{digits(5)}", digits(10)])
    if kind == "serial":
        return "일련번호", random.choice([f"SN-{digits(6)}", f"{pre}{digits(4)}-{digits(4)}", f"{digits(4)}-{digits(4)}-{digits(4)}"])
    if kind == "date":
        return random.choice(["가입일", "접수일", "결제일", "만료일"]), date()
    if kind == "money":
        return random.choice(["결제금액", "환불액", "미납액", "적립금"]), money()
    if kind == "count":
        return random.choice(["수량", "횟수", "인원"]), f"{random.randint(1, 500)}{random.choice(['개', '회', '명', '건', ''])}"
    if kind == "invoice":
        return "운송장번호", random.choice([digits(12), f"{digits(4)}-{digits(4)}-{digits(4)}", digits(13)])
    if kind == "member":
        return random.choice(["접수번호", "문서번호", "관리번호"]), random.choice([f"{pre}-{digits(5)}", f"제{random.randint(2019, 2026)}-{digits(4)}호"])
    return "시간", f"{random.randint(9, 20)}:{random.choice(['00', '10', '30', '45'])}"


# ───────────────────────── 업무별 말 ─────────────────────────
DOMAINS = {
    "고객상담": {
        "pre": ["", "", "상담 접수", "전화 상담 결과", "불만 접수 건", "환불 문의 건", "챗봇 이관 건", "재상담 필요", "해지 상담", "오늘 통화 내용"],
        "who": ["고객", "고객님", "님", "씨", "회원님", "문의자"],
        "things": ["상담 이력", "불만 유형", "환불 규정", "응대 매뉴얼", "통화 녹취", "처리 현황", "만족도 결과"],
    },
    "인사서류": {
        "pre": ["", "", "입사 지원서", "근로계약서 작성 건", "급여 이체 신청서", "재직증명서 발급 건", "인사기록카드", "연말정산 서류", "퇴직금 정산 서류"],
        "who": ["사원", "대리", "과장", "지원자", "입사자", "님", "인턴"],
        "things": ["근로계약서", "이력서", "인사기록카드", "서약서", "증빙 서류", "경력증명서", "동의서"],
    },
    "견적메일": {
        "pre": ["", "", "안녕하세요.", "견적 요청 건", "견적서 송부", "견적 회신", "단가 문의 관련", "재견적 요청", "발주 전 확인"],
        "who": ["담당자", "대표", "부장", "실장", "과장", "님", "이사"],
        "things": ["견적서", "품목 내역", "단가표", "납기 조건", "결제 조건", "유효 기간", "할인율"],
    },
    "병원예약": {
        "pre": ["", "", "예약 문의", "진료 예약 건", "예약 변경 요청", "초진 접수", "검진 예약", "전화 예약", "온라인 예약 접수"],
        "who": ["환자", "환자분", "보호자", "님", "씨", "예약자"],
        "things": ["진료 일정", "예약 시간", "검진 항목", "담당 원장 시간표", "대기 명단", "문진표"],
    },
    "학원명부": {
        "pre": ["", "", "수강생 명부", "신규 원생 등록", "수강 신청 건", "반 배정 명단", "수강료 납부 명단", "학부모 연락망"],
        "who": ["학생", "원생", "학부모님", "어머님", "아버님", "님", "군", "양"],
        "things": ["수강생 명부", "반 배정표", "출석부", "수강 과목", "납부 현황", "레벨 테스트 결과"],
    },
    "인사": {
        "pre": ["", "", "인사팀 공지", "근태 연락", "연차 관리", "당직 교대 건", "채용 면접 일정", "워크숍 참석 조사"],
        "who": ["사원", "대리", "과장", "팀장", "지원자", "인턴", "님", "주임"],
        "things": ["근무표", "급여 명세서", "평가 양식", "연차 현황", "교육 일정", "채용 공고", "조직도"],
    },
    "병원": {
        "pre": ["", "", "원무과 전달", "진료 후 안내", "검사 결과 안내", "보험 서류 요청", "입원 수속 건", "수납 창구"],
        "who": ["환자", "환자분", "보호자", "님", "원장", "간호사"],
        "things": ["진료 일정", "예약 현황", "검사 장비", "대기 순번", "처방 목록", "병동 배정표", "소독 점검표"],
    },
    "학원": {
        "pre": ["", "", "학부모 상담", "보강 안내", "셔틀 차량 안내", "결석 연락", "교무실 메모"],
        "who": ["학생", "원생", "학부모님", "어머님", "아버님", "강사", "선생님", "군", "양"],
        "things": ["시간표", "교재 목록", "출석부", "모의고사 일정", "강의실 배정", "특강 안내문"],
    },
    "거래처메일": {
        "pre": ["", "", "안녕하세요.", "거래처 회신", "세금계산서 건", "납품 일정 건", "계약 갱신 건", "첨부 확인 바랍니다."],
        "who": ["담당자", "대표", "부장", "실장", "차장", "님", "이사"],
        "things": ["견적서", "계약서 초안", "납품 일정", "단가표", "발주서", "회의 자료", "세금계산서"],
    },
    "배송": {
        "pre": ["", "", "배송 요청", "반품 접수", "재발송 건", "수령 확인", "택배 기사 전달", "출고 대기"],
        "who": ["수령인", "받는 분", "보내는 분", "고객", "님", "기사", "주문자"],
        "things": ["출고 목록", "포장 상태", "배송 일정", "재고 수량", "반품 상자", "송장 출력", "창고 정리"],
    },
}

MY_DOCS = ["고객상담", "인사서류", "견적메일", "병원예약", "학원명부"]

ITEM_LABELS = {
    PHONE: ["연락처", "전화번호", "휴대폰", "휴대전화", "핸드폰 번호", "전화", "비상연락망", "H.P", "Tel", "팩스 말고 직통"],
    EMAIL: ["이메일", "메일", "메일 주소", "전자우편", "E-mail", "email", "수신 메일"],
    RRN: ["주민등록번호", "주민번호", "주민 번호", "주민등록 번호"],
    ACCOUNT: ["계좌번호", "계좌", "환불 계좌", "입금 계좌", "지급 계좌", "급여 계좌", "통장 번호"],
    NAME: ["성명", "이름", "예금주", "담당자", "신청인", "고객명"],
}

# (조사, 메모투, 존댓말)
ACTIONS = {
    PHONE: [("으로", "연락 요청", "연락 부탁드립니다"), ("으로", "변경 요청함", "변경해 주시기 바랍니다"), ("으로", "문자 발송함", "문자를 발송했습니다"),
            ("", "확인함", "확인했습니다"), ("을", "등록 완료", "등록해 드렸습니다"), ("은", "결번임", "없는 번호로 확인됩니다"), ("", "통화 안 됨", "통화가 되지 않았습니다")],
    EMAIL: [("으로", "발송 요청", "발송 부탁드립니다"), ("으로", "자료 보냄", "자료를 보내드렸습니다"), ("", "변경함", "변경했습니다"),
            ("은", "반송됨", "반송되었습니다"), ("을", "수신처로 등록함", "수신처로 등록했습니다"), ("으로", "회신 바람", "회신해 주시기 바랍니다")],
    RRN: [("", "확인함", "확인했습니다"), ("을", "대조 요청", "대조해 주시기 바랍니다"), ("으로", "본인 인증함", "본인 인증을 마쳤습니다"),
          ("", "수집 동의 받음", "수집 동의를 받았습니다"), ("은", "오기재로 정정 요청", "잘못 기재되어 정정 부탁드립니다")],
    ACCOUNT: [("으로", "환불 요청", "환불 부탁드립니다"), ("으로", "입금함", "입금해 드렸습니다"), ("으로", "이체 바람", "이체해 주시기 바랍니다"),
              ("", "확인함", "확인했습니다"), ("을", "자동이체로 등록함", "자동이체로 등록했습니다"), ("은", "해지 계좌임", "해지된 계좌로 확인됩니다")],
}
NAME_ACTIONS = [("", " 방문 예정", " 방문하실 예정입니다"), ("", " 연락 요청함", " 연락을 요청하셨습니다"), ("", " 건 처리 완료", " 건을 처리했습니다"),
                ("은", " 금일 부재", " 오늘 부재중입니다"), ("이", " 직접 접수함", " 직접 접수하셨습니다"), ("을", " 담당으로 지정함", " 담당으로 지정했습니다"),
                ("", " 확인 바람", " 확인 부탁드립니다"), ("", "에게 전달 바람", "께 전달해 주시기 바랍니다"), ("", " 환불 문의함", " 환불을 문의하셨습니다")]

GENERIC = [("을", "확인 요청", "확인 부탁드립니다"), ("을", "검토함", "검토했습니다"), ("을", "수정 요청", "수정해 주시기 바랍니다"),
           ("을", "공유함", "공유해 드렸습니다"), ("은", "내일까지 마감", "내일까지 마감해 주시기 바랍니다"), ("을", "다시 정리함", "다시 정리했습니다"),
           ("은", "이상 없음", "이상 없었습니다"), ("을", "회의에서 논의 예정", "회의에서 논의하겠습니다"), ("이", "변경됨", "변경되었습니다"),
           ("", "관련 문의 있음", "관련하여 문의드립니다")]
NUM_END = [("", "확인함", "확인했습니다"), ("으로", "처리 요청", "처리 부탁드립니다"), ("", "접수됨", "접수되었습니다"), ("은", "오류 있음", "오류가 있었습니다"),
           ("을", "조회 바람", "조회해 주시기 바랍니다"), ("", "기준으로 정산함", "기준으로 정산했습니다")]
NO_VALUE = ["전화번호 변경 여부 확인", "이메일 수신 동의 받기", "계좌 정보는 별도 관리", "주민등록번호 수집 금지 안내", "연락처 누락분 점검",
            "담당자 지정 필요", "예금주 일치 여부 점검", "고객명 표기 통일"]


# ───────────────────────── 자유 구성 문장 ─────────────────────────
# 값 뒤에 조사·서술어가 바로 붙는 모양, 괄호·꺾쇠, 직함 앞뒤의 이름, 다양한 일반 업무 말을 만든다.
NOUNS = """회의 일정 보고서 예산 경조금 교육 안건 자료 결재 승인 휴가 출장 근태 급여 수당 상여 평가 채용 면접 공고 계약 견적 발주 납품 검수
재고 출고 입고 반품 교환 환불 결제 청구 영수증 세금 정산 마감 점검 공사 청소 주차 식당 메뉴 간식 비품 복합기 노트북 모니터 전화기
홈페이지 게시판 비밀번호 계정 권한 서버 백업 업데이트 오류 문의 상담 예약 접수 처방 검진 진료 수술 입원 퇴원 보험 서류 동의서 신청서
수업 강의 교재 시험 성적 과제 방학 특강 셔틀 급식 상담실 학부모 설명회 행사 워크숍 송년회 기념품 현수막 안내문 공지 규정 지침 절차
담당 부서 지점 본점 창고 매장 회의실 강당 로비 엘리베이터 화장실 냉난방 소방 훈련 보안 출입증 명함 도장 택배 우편 운송 배송 경로""".split()
PLACES = ["3층 회의실", "2층 상담실", "1층 로비", "본관 강당", "지하 주차장", "5층 휴게실", "별관 301호", "온라인", "현장"]
VERBS = [("진행", "진행함", "진행합니다"), ("확정", "확정함", "확정되었습니다"), ("변경", "변경 요청", "변경해 주시기 바랍니다"),
         ("취소", "취소됨", "취소되었습니다"), ("연기", "연기 예정", "연기하기로 했습니다"), ("지급", "지급함", "지급했습니다"),
         ("제출", "제출 바람", "제출해 주세요"), ("확인", "확인 요망", "확인 부탁드려요"), ("안내", "안내함", "안내드립니다"),
         ("요청", "요청함", "요청드립니다"), ("완료", "완료함", "완료했어요"), ("예정", "예정임", "예정입니다"),
         ("가능", "가능함", "가능하십니다"), ("필요", "필요함", "필요하다고 하십니다"), ("원함", "원함", "원하십니다"),
         ("보류", "보류 중", "보류하고 있습니다"), ("공유", "공유 바람", "공유해 주시면 감사하겠습니다")]
ROLES = ["고객", "회원", "매니저", "팀장", "대리", "과장", "부장", "주임", "사원", "원장", "선생", "학생", "환자", "보호자", "강사",
         "지원자", "입사자", "담당자", "대표", "실장", "기사", "어머니", "아버지", "환자명", "받는 분", "보내는 분", "예금주", "신청인", "수강생"]
UNITS = ["원", " 원", "만 원", "만원", "명", "건", "개", "부", "회", "%", "분", "일", "시간", "박스", "층", "호"]


def when():
    y, m, d = random.randint(23, 27), random.randint(1, 12), random.randint(1, 28)
    return random.choice([f"{y}/{m:02d}/{d:02d}", f"20{y}-{m:02d}-{d:02d}", f"20{y}.{m:02d}.{d:02d}", f"{m}월 {d}일",
                          f"오전 {random.randint(8, 11)}시 {random.choice(['', '30분', '15분'])}".strip(),
                          f"오후 {random.randint(1, 6)}시", "내일", "이번 주 금요일", "다음 달 초", "월말", "어제", "금일"])


def amount():
    n = random.randint(1, 990) * random.choice([1, 10, 100, 1000])
    return f"{n:,}{random.choice(UNITS)}"


def noun_phrase():
    s = random.choice(NOUNS)
    if random.random() < 0.4:
        s += " " + random.choice(NOUNS)
    return s


def clause(memo):
    parts = []
    if random.random() < 0.5:
        parts.append(when() + random.choice(["", "에", "까지", "부터", " 중으로"]))
    if random.random() < 0.25:
        parts.append(random.choice(PLACES) + "에서")
    n = noun_phrase()
    parts.append(n + josa(n, random.choice(["을", "은", "이"])))
    if random.random() < 0.4:
        a = amount()
        parts.append(a + random.choice(["", josa(a, "으로"), " 정도"]))
    if random.random() < 0.3:
        n2 = noun_phrase()
        parts.append(n2 + random.choice([" 관련해서", " 때문에", " 후에", " 전에", "도 함께"]))
    _, m, p = random.choice(VERBS)
    parts.append(m if memo else p)
    return " ".join(parts)


def free_negative(memo):
    s = clause(memo)
    r = random.random()
    if r < 0.15:
        s = random.choice(["제목: ", "[공지] ", "참고로 ", "안녕하세요. ", "From: ", "Tel. 안내 - ", "E-mail 수신 ", "메모) "]) + s
    elif r < 0.3:
        h, v = distractor()
        s = f"{h} {v}" + random.choice([" 건, ", " - ", ", ", " / ", "("]) + s + ")" * 0
    elif r < 0.4:
        s += " " + clause(memo)
    if random.random() < 0.15:
        s += " (" + random.choice(["ORD-", "NO.", "A-", "INV-"]) + digits(8) + "-" + digits(4) + ")"
    if not memo and random.random() < 0.7:
        s += "."
    return s, "0" * len(s)


def free_positive(dom, memo, meta):
    b = Builder()
    r = random.random()
    if r < 0.3:
        b.add(clause(memo) + random.choice([". ", ", ", " / "]))
    elif r < 0.55:
        b.add(random.choice(dom["pre"] or [""]) + " ")
    elif r < 0.65:
        h, v = distractor()
        b.add(f"{h} {v}" + random.choice([" 건, ", ", ", " / "]))

    def put(cls):
        b.add(value_of(cls, meta), cls)

    def labelled(cls):
        label = random.choice(ITEM_LABELS[cls] + {PHONE: ["번호", "Tel.", "제 번호"], EMAIL: ["회신 메일", "E-mail.", "메일"],
                                                  ACCOUNT: ["계좌"], RRN: ["주민번호"], NAME: ["성함"]}[cls])
        b.add(label + random.choice([" ", ": ", josa(label, "은") + " ", " ", " - "]))
        if cls == ACCOUNT and random.random() < 0.5:
            b.add(random.choice(BANKS) + " ")
        put(cls)

    others = random.sample([PHONE, EMAIL, RRN, ACCOUNT], random.choices([1, 2], [70, 30])[0])
    has_name = random.random() < 0.65
    shape = random.choice(["paren", "owner", "list", "angle", "plain", "plain"])
    if has_name:
        role = random.choice(ROLES)
        if random.random() < 0.5:
            b.add(role + " ")
            put(NAME)
            if random.random() < 0.25:
                b.add("님")
        else:
            put(NAME)
            b.add(random.choice([" " + role, "님", " 님", " " + role + "님", " 씨", "", ""]))
        if shape == "paren":
            b.add(random.choice(["(", " ("]))
            for i, cls in enumerate(others):
                if i:
                    b.add(random.choice([", ", " / "]))
                put(cls)
            b.add(")")
            b.add(random.choice(["", "", "께 ", "에게 ", "의 ", " ", "이 "]))
            if random.random() < 0.6:
                b.add(" " + clause(memo))
            return tidy(b, memo)
        if shape == "angle" and EMAIL in others:
            b.add(" <")
            put(EMAIL)
            b.add(">")
            return tidy(b, memo)
        b.add(random.choice({"owner": ["의 ", " "], "list": [", ", " / ", " | "]}.get(
            shape, ["이 ", "은 ", "에게 ", "께 ", ", ", " - ", " "])))
    for i, cls in enumerate(others):
        if i:
            b.add(random.choice([", ", " / ", ", ", " | ", "이고 ", "이며 "]))
        if random.random() < 0.8:
            labelled(cls)
        else:
            put(cls)
    tails = ["임", "", "로 연락", "로 요청", " 확인"] if memo else \
        ["입니다", "이에요", "예요", "인데 확인 부탁드립니다", "로 보내 주세요", "으로 지급했습니다", "까지 적어 주셨습니다", "라고 하셨습니다"]
    b.add(random.choice(tails + [""]))
    if random.random() < 0.3:
        b.add(random.choice([". ", ", "]) + clause(memo))
    return tidy(b, memo)


def tidy(b, memo):
    if not memo and random.random() < 0.6:
        b.add(".")
    return b.done()


# ───────────────────────── 내 문서 5종의 문장 모양 (3차) ─────────────────────────
MORE_GIVEN = list("갑강개걸검격견결겸겨계곤골공과곽괄균긍기길김나낙난남낭내녀년념노농누눈늬다단달담당대댁더덕도독돈돌동두둔득등라락란람랑래랭량려력련렬렴렵령례로록론롱뢰료룡루류륙륜률륭르름릉리린림립마막만말망매맥맹먀면멸명모목몰몽묘무묵문물미민밀바박반발방배백번벌범법벽변별병보복본볼봄봉부북분불붕비빈빙사삭산살삼삽상새색생서석선설섬섭성세소속손솔송쇄쇠수숙순술숭슬습승시식신실심십쌍아악안알암압앙애액앵야약얀양어억언얼엄업에여역연열염엽영예오옥온올옹와완왈왕외요욕용우욱운울웅원월위유육윤율융은을음읍응의이익인일임입잉자작잔잠잡장재쟁저적전절점접정제조족존졸종좌주죽준줄중즉즐즙증지직진질짐집징차착찬찰참창채책처척천철첨첩청체초촉촌총최추축춘출충취측층치칙친칠침칭쾌타탁탄탈탐탑탕태택탱터토통퇴투퉁특틈파판팔패팽퍅편폄평폐포폭표품풍퓨프피필핍하학한할함합항해핵행향허헌험혁현혈혐협형혜호혹혼홀홍화확환활황회획횡효후훈훙훤훼휘휴휼흉흐흑흔흘흠흡흥희흰힐")
DEPARTMENTS = ["구매팀", "영업팀", "인사팀", "총무팀", "회계팀", "품질 담당", "자재 담당", "상담사", "수강생", "학부모", "보호자", "수령인",
               "받는 사람", "예금주", "예금주는", "문의는", "연락은", "접수자", "접수:", "변경:", "등록:", "From:", "접대 대상", "면접 대상", "추천인"]
AFTER_NAME = ["입니다", "입니다.", "이에요", "이고", ", ", "가 ", "이 ", "은 ", "는 ", "과 ", "와 ", " 님 건", " 님이 ", " 씨, ", " 씨가 ",
              " 사원 ", " 환자분 ", " 학생 ", " 어머님 ", " 아버님 ", " 기사님 ", " 고객께 ", " 연락처 ", " (중2)", " (초5)", " (고1)", " → ", "", ""]
SURNAME_WORDS = """위해 위치 위원회 위생 손님 손실 손해 보충 보고 보류 보관 남기신 남은 남성 첨부 첨부한 최종 최소 최근 심사 점심시간 임시 달성률 오늘 오전 오후
망설임 김치 구매 구내식당 희망 희소 배송 배정 배포 한도 한글 한번 미납 미리 산정 산업 세종 정산 정리 정상 이용 이번 이상 박람회 박스 조회 조정 조치
강의 강화 장소 장비 신청 신규 서비스 서명 안내 안건 전달 전체 전화 유지 유효 고객 고지 문서 문의 양식 백업 허가 성적 차감 차량 주문 주차 우선 우편
민원 지급 지점 지원 채용 원본 원인 방문 방침 공지 공유 현황 현장 함께 변경 변동 여부 여유 추가 추천 도착 도입 소속 소요 석식 설치 길이 연차 연결
표시 명단 명세 기간 기준 라벨 반품 반영 왕복 금액 금지 옥상 육아 인원 인수 맹점 제출 제외 모집 모두 탁상 국내 어제 은행 편의 용도""".split()
PHRASES = ["{w} 부탁드립니다", "{w} 바랍니다", "{w} 확인 요청", "{w} 관련 안내", "{w}을 남겨 주세요", "{w}은 다음 주 예정입니다", "{w} 후 회신 예정", "{w}했습니다"]
COMPANY = ["산업", "테크", "상사", "식품", "유통", "정밀", "물산", "건설"]
TITLES = ["대리", "과장", "차장", "부장", "이사", "선임", "책임", "팀장", "매니저", "실장"]


def company():
    w = random.choice(["한", "누", "다", "새", "가", "온", "해", "솔", "빛", "참"]) + random.choice(["울", "리", "온", "봄", "람", "빛", "솔", "결"])
    return random.choice(["", "(주)", "주식회사 "]) + w + random.choice(COMPANY)


def biz_number():
    return f"{digits(3)}-{digits(2)}-{digits(5)}"


def doc_positive(domain, memo, meta):
    b = Builder()

    def put(cls):
        b.add(value_of(cls, meta), cls)

    def end(a, c):
        b.add(a if memo else c)

    r = random.random()
    if r < 0.45:  # 직함·부서 뒤의 이름, 다양한 조사
        if random.random() < 0.3:
            b.add(random.choice(dom_lead(domain)) + " ")
        if random.random() < 0.2:
            b.add(company() + " ")
        d = random.choice(DEPARTMENTS)
        b.add(d + random.choice([" ", " ", ": "]))
        put(NAME)
        tail = random.choice(AFTER_NAME)
        b.add(tail)
        if tail == " → ":
            put(NAME)
        elif tail and not tail.startswith("입니") and tail not in ("이에요",):
            if random.random() < 0.3:
                put(PHONE)
                b.add(" ")
            b.add(clause(memo))
    elif domain == "견적메일":
        if random.random() < 0.6:  # 명함·서명
            b.add(random.choice(["명함: ", "서명 ", "보낸 사람: ", ""]) + company() + " " + random.choice(TITLES) + " ")
            put(NAME)
            b.add(random.choice([" | M ", " / H.P ", " | Mobile ", " / T. "]))
            put(PHONE)
            b.add(random.choice([" | E ", " / Email ", " | ", " / E. "]))
            put(EMAIL)
        else:
            b.add("견적서는 ")
            put(EMAIL)
            b.add(f"로 보내 주시고, 사업자등록번호는 {biz_number()}")
            end("임", "입니다.")
    elif domain == "병원예약":
        b.add(f"{when()} {random.randint(9, 17)}:{random.choice(['00', '10', '30', '40'])} 예약, " if random.random() < 0.6 else "")
        b.add(random.choice(["환자명 ", "예약자 ", "성함 "]))
        put(NAME)
        cls = random.choice([RRN, PHONE])
        b.add(", " + random.choice(ITEM_LABELS[cls]) + " ")
        put(cls)
        end(" 접수", "로 접수되었습니다.")
    elif domain == "학원명부":
        put(NAME)
        b.add(random.choice([" (중1)", " (중3)", " (초6)", " (고2)", "", " 학생"]) + random.choice([" / ", " | ", ", "]))
        b.add(random.choice(["보호자 번호 ", "학부모 연락처 ", "어머니 ", "아버지 ", ""]))
        put(PHONE)
        b.add(random.choice([" / 교재비 ", " / 수강료 ", " | 납부액 "]) + amount())
    elif domain == "인사서류":
        b.add(random.choice(["신규 입사자 ", "퇴사 예정자 ", "대상 직원 ", "지원자 "]))
        put(NAME)
        b.add("(")
        put(RRN)
        b.add(random.choice([")의 급여 계좌는 ", ") 급여 계좌 "]) + random.choice(BANKS) + " ")
        put(ACCOUNT)
        end("", "입니다.")
    else:  # 고객상담
        b.add(random.choice(["대금 ", "환불금 ", "차액 "]) + amount() + random.choice(["은 ", " "]) + random.choice(BANKS) + " ")
        put(ACCOUNT)
        b.add(random.choice(["(예금주 ", " (명의 "]))
        put(NAME)
        b.add(")")
        end(" 송금 요청", "로 송금 부탁드립니다.")
    return b.done()


def dom_lead(domain):
    return [x for x in DOMAINS[domain]["pre"] if x] or ["참고"]


def word_negative(memo):
    """성씨와 같은 글자로 시작하는 일반 낱말, 사업자등록번호 문장"""
    if random.random() < 0.2:
        s = random.choice([f"사업자등록번호는 {biz_number()}", f"{company()} 사업자번호 {biz_number()}"]) + ("임" if memo else "입니다.")
    else:
        s = random.choice(PHRASES).format(w=random.choice(SURNAME_WORDS))
        if random.random() < 0.6:
            s = random.choice(SURNAME_WORDS) + " " + s
        if random.random() < 0.3:
            s = clause(memo) + " " + s
    return s, "0" * len(s)


# ───────────────────────── 긴 관리 번호와 헷갈리는 낱말 (4차) ─────────────────────────
def long_id():
    """개인정보가 아닌 긴 번호. (머리글, 값)"""
    letters = "".join(random.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(4))
    day = f"{random.randint(2022, 2027)}{random.randint(1, 12):02d}{random.randint(1, 28):02d}"
    return random.choice([
        lambda: (random.choice(["발주서", "첨부한 발주서", "주문", "접수번호", "전표"]), day + digits(random.randint(3, 6))),
        lambda: (random.choice(["주문", "주문번호", "발주 번호"]), f"ORD-{day}-{digits(4)}"),
        lambda: (random.choice(["계약 번호", "모델명", "제품 번호"]), f"SN-{letters}-{digits(2)}{letters[:2]}"),
        lambda: ("모델명", f"SN-{letters}-{letters[::-1]}"),
        lambda: (random.choice(["주문", "예약", "송장"]), f"#{digits(random.randint(5, 8))}"),
        lambda: (random.choice(["주문", "출고 번호"]), f"T{digits(7)}"),
    ])()


HARD_PHRASES = ["남기신 번호", "남기신 연락처", "남겨 주신 메일", "남기신 내용", "최종 보고서", "최종 확인", "최종본", "최신 자료", "첨부한 파일", "보충 수업"]


def hard_negative(memo):
    r = random.random()
    if r < 0.65:
        h, v = long_id()
        tail = random.choice([" 관련 문의", " 건", " 제품", " 갱신일", " 확인", ""])
        _, m, q = random.choice(VERBS)
        s = f"{h} {v}{tail}" + random.choice(["는 ", " ", " - ", ", "]) + (clause(memo) if random.random() < 0.5 else (m if memo else q))
    else:
        s = random.choice(HARD_PHRASES) + random.choice(["를 ", "는 ", " ", "은 "]) + clause(memo)
    if not memo and random.random() < 0.7:
        s += "."
    return s, "0" * len(s)


def hard_positive(memo, meta):
    """긴 관리 번호나 헷갈리는 낱말 옆에 진짜 개인정보가 있는 문장"""
    b = Builder()

    def put(cls):
        b.add(value_of(cls, meta), cls)

    if random.random() < 0.55:
        h, v = long_id()
        b.add(f"{h} {v} " + random.choice(["관련 문의는 ", "건 담당 ", "확인 요청, ", "/ "]))
        put(NAME)
        b.add(random.choice([" 팀장", " 부장", " 이사", " 고객", ""]))
        b.add(random.choice(["(", " "]))
        opened = b.text[-1] == "("
        put(random.choice([EMAIL, PHONE]))
        b.add((")" if opened else "") + ("에게 전달" if memo else "에게 주세요."))
    else:
        if random.random() < 0.5:
            put(NAME)
            b.add(random.choice([" 님이 ", " 고객이 ", "님께서 "]))
        b.add(random.choice(HARD_PHRASES[:4]) + random.choice([" ", ": "]))
        put(random.choice([PHONE, PHONE, EMAIL]))
        b.add(random.choice(["로 ", "으로 ", " "]) + ("다시 연락함" if memo else "다시 연락드렸습니다."))
    return b.done()


class Builder:
    def __init__(self):
        self.text, self.label = [], []

    def add(self, s, cls=O):
        self.text.append(s)
        self.label.append(str(cls) * len(s))

    def done(self):
        return "".join(self.text), "".join(self.label)


def value_of(cls, meta):
    v, variant = MAKERS[cls]()
    meta["values"].append([cls, variant])
    return v


def add_item(b, cls, dom, memo, meta, last):
    """항목 하나를 문장에 넣는다. last가 아니면 서술어 없이 끝낸다."""
    label = random.choice(ITEM_LABELS[cls])
    if cls == NAME:
        if random.random() < 0.25:
            b.add(label + random.choice([" ", ": ", " - ", " "]))
        v = value_of(NAME, meta)
        b.add(v, NAME)
        who = random.choice(dom["who"])
        attach = who in ("님", "씨", "군", "양")
        tail = "" if random.random() < 0.15 else ((random.choice(["", " "]) if attach else " ") + who)
        b.add(tail)
        if last:
            j, m, p = random.choice(NAME_ACTIONS)
            b.add((josa(tail or v, j) if j else "") + (m if memo else p))
        return
    j, m, p = random.choice(ACTIONS[cls])
    r = random.random()
    if r < 0.65:
        b.add(label + random.choice([" ", " ", ": ", "은 " if josa(label, "은") == "은" else "는 ", " - "]))
    if cls == ACCOUNT and random.random() < 0.5:
        b.add(random.choice(BANKS) + " ")
    v = value_of(cls, meta)
    b.add(v, cls)
    if last:
        b.add((josa(v, j) if j else "") + " " + (m if memo else p))


def make_positive(dom, memo, meta):
    b = Builder()
    pre = random.choice(dom["pre"])
    if pre:
        b.add(pre + random.choice([" ", " ", ", ", " - ", ": "]))
    if random.random() < 0.15:
        h, v = distractor()
        b.add(f"{h} {v}, ")
    count = random.choices([1, 2, 3], [60, 28, 12])[0]
    classes = random.sample([PHONE, EMAIL, RRN, ACCOUNT, NAME], count)
    if NAME in classes:  # 이름은 보통 앞에 온다
        classes.remove(NAME)
        classes.insert(0 if random.random() < 0.8 else len(classes), NAME)
    for i, cls in enumerate(classes):
        add_item(b, cls, dom, memo, meta, i == len(classes) - 1)
        if i < len(classes) - 1:
            b.add(random.choice([", ", " / ", " ", ", "]))
    if not memo and random.random() < 0.6:
        b.add(".")
    if random.random() < 0.08:
        h, v = distractor()
        b.add(f" ({h} {v})")
    return b.done()


def make_negative(dom, memo, meta):
    pre = random.choice(dom["pre"])
    pre = pre + " " if pre else ""
    r = random.random()
    if r < 0.45:  # 일반 업무 문장
        thing = random.choice(dom["things"] + (NO_VALUE if r < 0.08 else []))
        j, m, p = random.choice(GENERIC)
        lead = random.choice(["", "", "이번 주 ", "다음 달 ", "금일 ", "해당 ", "담당자별 ", "지난번 "])
        s = f"{pre}{lead}{thing}{josa(thing, j) if j else ''} {m if memo else p}"
    else:  # 개인정보 아닌 숫자
        parts = []
        for _ in range(random.choices([1, 2, 3], [70, 24, 6])[0]):
            h, v = distractor()
            parts.append((h + random.choice([" ", ": ", " "]), v))
        j, m, p = random.choice(NUM_END)
        h, v = parts[-1]
        s = pre + ", ".join(a + c for a, c in parts) + (josa(v, j) if j else "") + " " + (m if memo else p)
    if not memo and random.random() < 0.6:
        s += "."
    return s, "0" * len(s)


def cell_value(cls, meta):
    """엑셀에 저장된 값 모양: 구분 기호가 없거나 앞자리 0이 빠진 숫자를 포함한다."""
    r = random.random()
    if cls in (PHONE, RRN, ACCOUNT) and r < 0.45:
        groups = {PHONE: phone_groups, RRN: rrn_groups, ACCOUNT: account_groups}[cls]()
        v = "".join(groups)
        if random.random() < 0.5:
            v = v.lstrip("0") or v
        meta["values"].append([cls, True])
        return v
    return value_of(cls, meta)


def make_cell(dom, negative, meta):
    header_sep = random.random() < 0.6
    if negative:
        r = random.random()
        if r < 0.55:
            h, v = distractor()
        elif r < 0.85:
            h = random.choice(["등급", "상태", "비고", "상품명", "구분", "지점", "결제수단", "처리결과"])
            v = random.choice(["일반", "우수", "정상", "휴면", "해지", "완료", "보류", "신규", "본점", "강남지점", "신용카드",
                               "현금", "정기구독", "기본 요금제", "프리미엄", "해당 없음", "재확인 필요", "-", "Y", "N"] + dom["things"])
        else:  # 머리글 행
            s = random.choice(sum(ITEM_LABELS.values(), []) + ["번호", "가입일", "등급", "비고", "주문번호", "은행", "결제금액"])
            return s, "0" * len(s)
        b = Builder()
        if header_sep:
            b.add(h + ": ")
        b.add(v)
        return b.done()
    cls = random.choice([PHONE, EMAIL, RRN, ACCOUNT, NAME])
    b = Builder()
    if header_sep:
        b.add(random.choice(ITEM_LABELS[cls]) + ": ")
    b.add(cell_value(cls, meta), cls)
    return b.done()


def plan(n, shares):
    """비율을 정확히 맞춘 목록을 만들어 섞는다."""
    out = []
    for key, share in shares[:-1]:
        out += [key] * round(n * share)
    out += [shares[-1][0]] * (n - len(out))
    random.shuffle(out)
    return out


def generate(n, seed):
    random.seed(seed)
    n_cell = round(n * 0.10)
    n_sent = n - n_cell
    others = [d for d in DOMAINS if d not in MY_DOCS]
    specs = []
    for shape, count in (("sentence", n_sent), ("cell", n_cell)):
        domains = plan(count, [(d, 0.12) for d in MY_DOCS] + [(d, 0.08) for d in others])
        negatives = plan(count, [(True, 0.37), (False, 0.63)])
        tones = plan(count, [("memo", 0.5), ("polite", 0.5)]) if shape == "sentence" else ["cell"] * count
        specs += [(shape, d, neg, t) for d, neg, t in zip(domains, negatives, tones)]
    random.shuffle(specs)
    rows = []
    for shape, d, negative, tone in specs:
        while True:
            meta = {"domain": d, "tone": tone, "negative": negative, "values": []}
            dom = DOMAINS[d]
            if shape == "cell":
                text, label = make_cell(dom, negative, meta)
            else:
                memo = tone == "memo"
                roll = random.random()
                if roll > 0.88:
                    text, label = hard_negative(memo) if negative else hard_positive(memo, meta)
                elif not negative and d in MY_DOCS and roll < 0.4:
                    text, label = doc_positive(d, memo, meta)
                elif negative and roll < 0.3:
                    text, label = word_negative(memo)
                elif random.random() < 0.6:  # 자유 구성 문장
                    text, label = free_negative(memo) if negative else free_positive(dom, memo, meta)
                else:
                    text, label = (make_negative if negative else make_positive)(dom, memo, meta)
                if text != text.lstrip():
                    cut = len(text) - len(text.lstrip())
                    text, label = text[cut:], label[cut:]
            if len(text) <= MAX_LEN:
                break
        rows.append({"text": text, "label": label, "meta": meta})
    return rows


def save(rows, path):
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def spans(text, label):
    i = 0
    while i < len(text):
        j = i
        while j < len(text) and label[j] == label[i]:
            j += 1
        yield text[i:j], int(label[i])
        i = j


def marked(row):
    return "".join(s if c == O else f"⟦{LABELS[c]}:{s}⟧" for s, c in spans(row["text"], row["label"]))


def report(path):
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    n = len(rows)
    pct = lambda k, total: f"{k:,} ({k / total * 100:.1f}%)"
    bad = sum(len(r["text"]) != len(r["label"]) for r in rows)
    tones = Counter(r["meta"]["tone"] for r in rows)
    sent = tones["memo"] + tones["polite"]
    values = [v for r in rows for v in r["meta"]["values"]]
    print(f"[{path.name}] 문장 {n:,}개")
    print(f"  글자·정답 길이 불일치: {bad}")
    print(f"  내 문서 5종: {pct(sum(r['meta']['domain'] in MY_DOCS for r in rows), n)}")
    print("  업무별: " + ", ".join(f"{d} {k:,}" for d, k in Counter(r["meta"]["domain"] for r in rows).most_common()))
    print(f"  개인정보 없는 문장: {pct(sum(set(r['label']) == {'0'} for r in rows), n)}")
    print(f"  엑셀 셀 모양: {pct(tones['cell'], n)}")
    print(f"  메모투 / 존댓말: {pct(tones['memo'], sent)} / {pct(tones['polite'], sent)}")
    print(f"  변형 표기(이름 제외): {pct(sum(v for c, v in values if c != NAME), sum(c != NAME for c, _ in values))}")
    print("  항목 수: " + ", ".join(f"{LABELS[c]} {k:,}" for c, k in sorted(Counter(c for c, _ in values).items())))
    print(f"  길이: 최대 {max(len(r['text']) for r in rows)}, 평균 {sum(len(r['text']) for r in rows) / n:.1f}")
    print(f"  서로 다른 문장: {pct(len({r['text'] for r in rows}), n)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=60000)
    ap.add_argument("--dev-count", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--show", type=int, default=0, help="생성하지 않고 train.jsonl에서 N개를 보여 준다")
    args = ap.parse_args()
    train, dev = ROOT / "data" / "train.jsonl", ROOT / "data" / "dev.jsonl"
    if args.show:
        with open(train, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        for i, row in enumerate(random.Random(1).sample(rows, args.show), 1):
            m = row["meta"]
            print(f"{i:2}. [{m['domain']}/{m['tone']}] {marked(row)}")
        return
    save(generate(args.count, args.seed), train)
    save(generate(args.dev_count, args.seed + 1), dev)
    report(train)
    report(dev)


if __name__ == "__main__":
    main()
