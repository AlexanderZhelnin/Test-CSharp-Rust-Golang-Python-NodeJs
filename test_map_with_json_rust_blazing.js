
import http from "k6/http";

export const options = {
    insecureSkipTLSVerify: true,
    noConnectionReuse: false,
    vus: 100,
    duration: '20s'
};

export default () =>
{
    http.get('http://127.0.0.1:3003/mapJSONBlazingPtr?x=0&y=0');
};
