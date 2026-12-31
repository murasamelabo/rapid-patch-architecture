// 台帳タグ（I-07）を型にする。どれかが欠けると、コンパイルで失敗する
@export()
type component = {
  @minLength(1)
  @maxLength(32)
  name: string
  tier: 'core' | 'aux'
  exposure: 'public' | 'internal'
  @minLength(1)
  owner: string
  dataClass: 'public' | 'internal' | 'confidential'
  @description('外から届く URL のパス。書かなければ /api/<名前>/*')
  paths: string[]?
  @description('台数を固定する。サインインの状態をアプリが持つ部分など、1 台でしか動かせないときに 1 とする')
  @minValue(1)
  replicas: int?
}
