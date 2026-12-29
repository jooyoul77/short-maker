// 링크 수집 설정만 유지
export const CONFIG = {
  dogdripSearchUrls: [
    "https://www.dogdrip.net/index.php?mid=hotdeal&search_target=title&search_keyword=%EB%84%A4%EC%9D%B4%EB%B2%84%ED%8E%98%EC%9D%B4",
    "https://www.dogdrip.net/index.php?mid=userdog&search_target=title&search_keyword=%EB%84%A4%EC%9D%B4%EB%B2%84%ED%8E%98%EC%9D%B4",
    "https://www.dogdrip.net/index.php?mid=dogdrip&search_target=title&search_keyword=%EB%84%A4%EC%9D%B4%EB%B2%84%ED%8E%98%EC%9D%B4"
  ],
  etoland: {
    listUrl: "https://etoland.co.kr/b/hotdeal?search_type=subject_content&search_keyword=%EC%9D%BC%EC%9D%BC%EC%A0%81%EB%A6%BD",
    keyword: "일일적립"
  },
  postsToScan: 3,
  titleKeywords: ["네이버페이", "네페"],
  rewardLinkPatterns: ["campaign2.naver.com", "ofw.adison.co"],
  fixedMissionUrls: [],
  maxLinks: 40,
  alarmHour: 9
};
