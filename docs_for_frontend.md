# 인증 및 깃허브 리뷰 (로그인 ~ 정보 동기화 가이드)

프론트엔드 개발자님,
저희 서비스는 사용자가 GitHub OAuth로 로그인을 한 직후, 깃허브 공개 리포지토리의 정보를 긁어와서 기술 스택(Tech Stack)을 분석해 DB에 자동 동기화하는 구조로 되어 있습니다.

다음 세 가지 API를 순서대로 호출해 주시면 됩니다.

### Step 1. 깃허브 로그인 버튼 클릭

* **API 호출:** `POST /oauth/login`
* **동작:** 로그인 창이 아닌 **깃허브 로그인 페이지로 이동하기 위한 URL 주소**를 리턴합니다.
* **프론트 작업:** 사용자가 웹사이트에서 "GitHub로 시작하기" 버튼을 누르면 이 API를 호출하고, 반환받은 `login_url`로 브라우저 창을 이동(Redirect)시킵니다.

### Step 2. 로그인 완료 후 백엔드 콜백 및 토큰 수신

* **프론트 작업:** 현재 프론트엔드가 신경 쓸 API 호출은 없습니다!
* **동작:** 사용자가 깃허브 동의를 마치면, 백엔드의 `GET /oauth/callback?code=...` 주소로 알아서 돌아옵니다. 백엔드는 이 코드를 잡아서 정상 인증을 처리합니다.
* *(참고: 원래는 프론트엔드로 되돌아가게 세팅해야 하지만, 현재 구조상 깃허브가 백엔드로 보낸 후 토큰들을 추출하고 프론트엔드 쪽에 예쁘게 쏴주거나 LocalStorage 제어를 위한 추가 로직 연동 단계에 있습니다. 당장 프론트에서는 이 토큰들을 확보하는 것이 핵심 목적입니다.)*

### Step 3. (중요) 동기화 API 호출

* **API 호출:** `POST /users/me/sync-github`
* **Header 요구사항:**
  * `Authorization: Bearer <얻어낸 access_token>`
  * `github_token: <얻어낸 provider_token>`
* **동작:** 위에서 얻어낸 권한 토큰을 2개 다 넣어 이 API를 호출하면, 백엔드가 "이 사람 깃허브 가서 무슨 언어 제일 많이 쓰는지 분석해 줘!" 라고 하면서 DB의 프로필 테이블을 업데이트(또는 초기 회원가입)합니다.
* **프론트 작업:** 로그인이 완료되고 토큰을 확보한 직후(예: 온보딩 화면이나 메인 렌더링 직전), 위 API를 **무조건 1회 호출**해 주셔야 합니다. (이 API가 성공적으로 응답해야, 이 유저가 DB에 '가입 회원(Profile)'으로 기재되고 닉네임과 사진이 정상 표시됩니다.)

요약

Step 1. 깃허브 로그인 버튼 클릭
API 호출: POST /oauth/login

동작: 백엔드가 생성한 GitHub 인증 페이지 URL(login_url)을 리턴합니다.

프론트 작업: "GitHub로 시작하기" 버튼 클릭 시 이 API를 호출하고, 응답으로 받은 URL로 브라우저를 이동시킵니다.

예: window.location.href = res.data.login_url;

Step 2. 로그인 완료 및 토큰 수신 (Query String 추출)
동작 흐름:

사용자가 깃허브에서 '승인' 클릭.

깃허브가 백엔드 콜백(GET /oauth/callback)으로 code 전달.

백엔드가 토큰 교환 및 회원 처리를 마친 후, 프론트엔드 특정 주소로 리다이렉트 시킵니다.

리다이렉트 예시 주소:

<https://your-frontend.com/callback?access_token=...&provider_token=>...

프론트 작업:

위의 콜백 전용 페이지(Route)를 만듭니다.

해당 페이지가 마운트될 때 URL의 쿼리 스트링에서 access_token과 provider_token을 추출하여 LocalStorage 또는 상태 관리 라이브러리에 저장합니다.

Step 3. (중요) 동기화 API 호출
API 호출: POST /users/me/sync-github

Header 설정:

Authorization: Bearer <Step 2에서 얻은 access_token>

github_token: <Step 2에서 얻은 provider_token>

프론트 작업:

토큰 추출 및 저장이 완료된 직후, 이 API를 즉시 1회 호출합니다.

이 API 응답이 성공(200 OK)으로 돌아오면, 비로소 사용자의 프로필 정보(닉네임, 사진 등)가 DB에 생성된 것이므로 메인 페이지로 이동시킵니다.
