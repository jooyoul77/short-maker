// 사이트 구조가 바뀌면 이 파일만 고친다. (값은 C:\point-bot\config.json 의 naverpay 항목에서 가져옴)
export const CONFIG = {
  dogdripSearchUrls: [
    "https://www.dogdrip.net/index.php?mid=hotdeal&search_target=title&search_keyword=%EB%84%A4%EC%9D%B4%EB%B2%84%ED%8E%98%EC%9D%B4",
    "https://www.dogdrip.net/index.php?mid=userdog&search_target=title&search_keyword=%EB%84%A4%EC%9D%B4%EB%B2%84%ED%8E%98%EC%9D%B4",
    "https://www.dogdrip.net/index.php?mid=dogdrip&search_target=title&search_keyword=%EB%84%A4%EC%9D%B4%EB%B2%84%ED%8E%98%EC%9D%B4"
  ],
  postsToScan: 3,                         // 검색 결과에서 최신 글 몇 개를 볼지
  titleKeywords: ["네이버페이", "네페"],
  rewardLinkPatterns: ["campaign2.naver.com", "ofw.adison.co"],
  fixedMissionUrls: [],                   // 고정으로 돌 주소(미션 상세 등)를 여기에 추가
  maxLinks: 40,
  perLinkWaitSec: 6,
  clickTexts: ["포인트 받기", "적립받기", "적립 받기", "클릭 적립", "받기", "확인"],
  alreadyTexts: ["이미 적립", "이미 참여", "이미 지급", "종료된", "종료되었"],
  alarmHour: 9                            // 매일 이 시각(시)에 자동 실행
};
