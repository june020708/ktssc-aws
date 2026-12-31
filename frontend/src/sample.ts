// 화면을 만들기 위한 예시 값이다. 확정된 데이터 형식이 아니다.
// 서버가 생기면 이 파일을 지우고 서버가 준 값을 보여 준다. 화면에서 금액을 계산하지 않는다.

export const quote = {
  seller: "판매처 가",
  name: "무향 물티슈 80매",
  bundle: "3팩 묶음 2개, 총 6팩",
  packs: "6팩",
  total: "19,600원",
  reason:
    "4개를 비교해 조건에 모두 맞고 총액이 가장 낮은 상품을 골랐어요.",
  checks: [
    { name: "향", wanted: "무향", actual: "무향" },
    { name: "규격", wanted: "80매", actual: "80매" },
    { name: "수량", wanted: "정확히 6팩", actual: "3팩 × 2" },
    { name: "총액", wanted: "2만 원 이하", actual: "19,600원" },
  ],
  price: [
    { name: "3팩 9,300원 × 2", amount: "18,600원" },
    { name: "쿠폰 할인", amount: "−1,500원" },
    { name: "배송비", amount: "2,500원" },
  ],
};

export const notChosen = [
  { seller: "판매처 라", total: "19,800원", reason: "200원 더 비쌈" },
  { seller: "판매처 나", total: "20,500원", reason: "500원 초과" },
  { seller: "판매처 다", total: "18,500원", reason: "향 있음" },
];

export const comparison = [
  { seller: "판매처 다", detail: "향이 있는 상품, 무료배송", total: "18,500원" },
  { seller: "판매처 가", detail: "3팩 묶음 2개, 쿠폰 적용", total: "19,600원" },
  { seller: "판매처 라", detail: "6팩 묶음, 무료배송", total: "19,800원" },
  { seller: "판매처 나", detail: "6팩 묶음, 쿠폰 조건 미달", total: "20,500원" },
];

export const result = {
  orderId: "D-104",
  records: [
    { name: "금액", approved: "19,600원", paid: "19,600원", ordered: "19,600원" },
    { name: "판매처", approved: "가", paid: "가", ordered: "가" },
    { name: "수량", approved: "6팩", paid: "6팩", ordered: "6팩" },
    { name: "건수", approved: "1건", paid: "1건", ordered: "1건" },
  ],
};
